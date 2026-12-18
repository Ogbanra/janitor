#!/usr/bin/env python3
"""Janitor's fail-closed C: scratch reservation and read-only audit."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import time
import uuid

MIB = 1024 ** 2
CAP = 512 * MIB
FLOOR = 20 * 1024 ** 3
REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
TOKEN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")
HEX = re.compile(r"^[a-f0-9]{32}$")

def safe_stat(path):
    st = path.lstat()
    if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & REPARSE:
        raise ValueError("Link/reparse point refused: " + str(path))
    return st

def safe_chain(path):
    for p in [*reversed(path.parents), path]:
        safe_stat(p)

def optional_stat(path):
    try:
        return safe_stat(path)
    except FileNotFoundError:
        return None

def require_local(path):
    if os.name == "nt":
        import ctypes
        if not re.fullmatch(r"[A-Za-z]:", path.drive):
            raise ValueError("Expected a local drive path")
        if ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3, 5, 6):
            raise ValueError("Expected a local drive path")

def real_root():
    if os.name != "nt":
        raise ValueError("Live reservation mode requires Windows")
    raw = os.environ.get("LOCALAPPDATA", "")
    p = Path(raw)
    if not p.is_absolute() or p.drive.lower() != "c:" or any(x == ".." for x in p.parts):
        raise ValueError("No trusted C: LOCALAPPDATA; do not substitute another drive")
    require_local(p)
    safe_chain(p)
    if any("onedrive" in part.casefold() for part in p.parts):
        raise ValueError("Do not put scratch in OneDrive")
    return p / "CodexJanitor-v1"

@contextlib.contextmanager
def locked(path, *, readonly=False):
    st = optional_stat(path)
    if st is None and readonly:
        yield
        return
    if st is not None:
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            raise ValueError("Unsafe ledger lock")
    # A persistent lock file is intentional. Never unlink it; two processes
    # might otherwise lock different inodes for the same ledger name.
    f = path.open("rb" if readonly else "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            yield
    finally:
        f.close()

def bounded_usage(root, limit=15000):
    """No content reads. Raise on links, hardlinks, unsupported files or bounds."""
    safe_chain(root)
    total = count = 0
    until = time.monotonic() + 15
    todo = [root]
    while todo:
        parent = todo.pop()
        for p in parent.iterdir():
            count += 1
            if count > limit or time.monotonic() > until:
                raise ValueError("Scratch walk exceeded its bounds; inspect manually")
            st = safe_stat(p)
            if stat.S_ISDIR(st.st_mode):
                todo.append(p)
            elif stat.S_ISREG(st.st_mode) and st.st_nlink == 1:
                total += st.st_size
            else:
                raise ValueError("Ambiguous scratch entry: " + str(p))
    return total, count

class Ledger:
    def __init__(self, root, free):
        self.root, self.free = root, free
        safe_chain(root.parent)

    @contextlib.contextmanager
    def transaction(self, *, create=False, readonly=False):
        if create and optional_stat(self.root) is None:
            if self.free() < FLOOR:
                raise ValueError("Cannot initialize a ledger below 20 GiB")
            self.root.mkdir(exist_ok=True)
        safe_chain(self.root)
        with locked(self.root / "ledger.lock", readonly=readonly):
            path = self.root / "ledger.json"
            st = optional_stat(path)
            if st is not None:
                if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size > MIB:
                    raise ValueError("Unsafe or oversized ledger")
                rows = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(rows, dict):
                    raise ValueError("Invalid ledger format")
                for lease, row in rows.items():
                    if (not HEX.fullmatch(lease) or not TOKEN.fullmatch(row["task"])
                        or not TOKEN.fullmatch(row["owner"]) or type(row["bytes"]) is not int
                        or not 0 < row["bytes"] <= CAP):
                        raise ValueError("Invalid ledger record; do not reset or overwrite it")
            else:
                rows = {}
                # If a transaction was interrupted before publishing a ledger,
                # pending folders are never silently released or made reusable.
                if any(HEX.fullmatch(p.name) for p in self.root.iterdir()):
                    raise ValueError("Missing ledger with scratch still present")
            stray = [p.name for p in self.root.iterdir() if HEX.fullmatch(p.name) and p.name not in rows]
            if stray:
                raise ValueError("Unregistered scratch; stop and review exact paths: " + ", ".join(stray[:10]))
            yield rows, path

    def save(self, rows, path):
        part = self.root / ("ledger-" + uuid.uuid4().hex + ".tmp")
        with part.open("x", encoding="utf-8") as f:
            json.dump(rows, f, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(str(part), str(path))

    def reserve(self, task, owner, size, test_slot=False):
        if not TOKEN.fullmatch(task) or not TOKEN.fullmatch(owner) or not 0 < size <= CAP:
            raise ValueError("Invalid task, owner or budget")
        with self.transaction(create=True) as (rows, path):
            if len(rows) >= 128:
                raise ValueError("Too many live/stale reservations; inspect the ledger")
            if sum(r["bytes"] for r in rows.values() if r["task"] == task) + size > CAP:
                raise ValueError("Combined task reservations would exceed 512 MiB")
            if self.free() - sum(r["bytes"] for r in rows.values()) - size < FLOOR:
                raise ValueError("Projected free space below 20 GiB")
            if test_slot and any(r.get("test_slot") for r in rows.values()):
                raise ValueError("The single isolated test slot is already held")
            lease = uuid.uuid4().hex
            row = dict(task=task, owner=owner, bytes=size, peak_logical=0,
                       test_slot=test_slot, created_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
            # Record first. Crash after this point leaves a reserved ID, not
            # an untracked output folder. IDs are never re-used.
            rows[lease] = row
            self.save(rows, path)
            scratch = self.root / lease
            scratch.mkdir(exist_ok=False)
            return dict(lease=lease, scratch=str(scratch), **row)

    def measure(self, lease, owner):
        with self.transaction() as (rows, path):
            row, scratch = self.get(rows, lease, owner)
            total, count = bounded_usage(scratch)
            headroom = self.free()
            row["peak_logical"] = max(row["peak_logical"], total)
            self.save(rows, path)
            return dict(lease=lease, logical_bytes=total, entries=count,
                        free_bytes=headroom, ok=total <= row["bytes"] and headroom >= FLOOR, **row)

    def get(self, rows, lease, owner):
        if not HEX.fullmatch(lease) or lease not in rows or rows[lease]["owner"] != owner:
            raise ValueError("Unknown reservation or owner mismatch")
        return rows[lease], self.root / lease

    def release(self, lease, owner):
        with self.transaction() as (rows, path):
            row, scratch = self.get(rows, lease, owner)
            # Only a directory created by the guard with this exact lease,
            # empty and with all writers stopped; no file deletion or recursion.
            if optional_stat(scratch) is not None:
                safe_chain(scratch)
                scratch.rmdir()
            del rows[lease]
            self.save(rows, path)
            return dict(released=lease, **row)

    def report(self):
        safe_chain(self.root.parent)
        if optional_stat(self.root) is None:
            return dict(free_bytes=self.free(), reservations={})
        with self.transaction(readonly=True) as (rows, _):
            return dict(free_bytes=self.free(), reservations=rows)

def audit(root, seconds, entries):
    if not root.is_absolute() or ".." in root.parts:
        raise ValueError("Pass an absolute local path with no parent traversal")
    require_local(root)
    safe_chain(root)
    if seconds < 1 or seconds > 60 or entries < 1 or entries > 100000:
        raise ValueError("Audit bounds: 1-60 seconds and 1-100000 entries")
    until, seen, skipped, visited = time.monotonic() + seconds, set(), 0, 0
    results = {}
    # Depth-first and bounded. Partial figures are deliberately labeled.
    iters = [(None, os.scandir(root))]
    partial = False
    try:
        while iters:
            if visited >= entries or time.monotonic() > until:
                partial = True
                break
            group, iterator = iters[-1]
            p = next(iterator, None)
            if p is None:
                iterator.close()
                iters.pop()
                continue
            visited += 1
            if not group:
                group = p.name
            try:
                # Windows directory entries can omit hard link counts and file IDs.
                st = os.lstat(p.path)
                attrs = getattr(st, "st_file_attributes", 0)
                if attrs & REPARSE or stat.S_ISLNK(st.st_mode):
                    skipped += 1
                elif stat.S_ISDIR(st.st_mode):
                    iters.append((group, os.scandir(p.path)))
                elif stat.S_ISREG(st.st_mode):
                    key = (st.st_dev, st.st_ino)
                    if st.st_nlink > 1 and key in seen:
                        continue
                    if st.st_nlink > 1:
                        seen.add(key)
                    results[group] = results.get(group, 0) + st.st_size
                else:
                    skipped += 1
            except OSError:
                skipped += 1
    finally:
        for _, iterator in iters:
            iterator.close()
    return dict(root=str(root), free_bytes=shutil.disk_usage(root).free,
                partial=partial or skipped > 0, skipped=skipped, visited=visited, size_kind="logical_bytes",
                top=[dict(path=str(root / key), logical_bytes=size) for key, size in
                     sorted(results.items(), key=lambda i: (-i[1], i[0]))[:15]])

def main():
    args = argparse.ArgumentParser()
    sub = args.add_subparsers(dest="command", required=True)
    r = sub.add_parser("reserve")
    r.add_argument("task")
    r.add_argument("owner")
    r.add_argument("mib", type=int)
    r.add_argument("--test-slot", action="store_true")
    for name in ("measure", "release"):
        p = sub.add_parser(name)
        p.add_argument("lease")
        p.add_argument("owner")
    sub.add_parser("report")
    a = sub.add_parser("audit")
    a.add_argument("root", type=Path)
    a.add_argument("--seconds", type=int, default=15)
    a.add_argument("--entries", type=int, default=25000)
    h = sub.add_parser("health", help="read local Windows drive and event metadata")
    h.add_argument("drive")
    h.add_argument("--days", type=int, default=14)
    h.add_argument("--vendor-uncorrectable", type=int,
                   help="optional matching vendor raw counter; verify the disk identity first")
    h.add_argument("--sata-crc-delta", type=int,
                   help="optional increase between matching readings; not a lifetime total")
    opt = args.parse_args()
    try:
        if opt.command == "health":
            sys.dont_write_bytecode = True
            from drive_health import health
            result = health(opt.drive, opt.days, opt.vendor_uncorrectable, opt.sata_crc_delta)
        elif opt.command == "audit":
            result = audit(opt.root, opt.seconds, opt.entries)
        else:
            root = real_root()
            ledger = Ledger(root, lambda: shutil.disk_usage(root.parent).free)
            if opt.command == "reserve":
                result = ledger.reserve(opt.task, opt.owner, opt.mib * MIB, opt.test_slot)
            elif opt.command == "report":
                result = ledger.report()
            else:
                result = getattr(ledger, opt.command)(opt.lease, opt.owner)
        print(json.dumps(result, ensure_ascii=True))
        return 0 if result.get("ok", True) else 3
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, OverflowError) as err:
        print(json.dumps(dict(ok=False, error=str(err)), ensure_ascii=True), file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
