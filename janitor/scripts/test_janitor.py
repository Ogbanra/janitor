import json
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from janitor import CAP, FLOOR, MIB, Ledger, audit

def expect(msg, fn):
    try:
        fn()
    except (ValueError, OSError) as err:
        assert msg in str(err), (msg, str(err))
    else:
        raise AssertionError("Unexpected acceptance: " + msg)

def run():
    with TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        free = [FLOOR - 1]
        ledger = Ledger(root / "scratch", lambda: free[0])
        assert ledger.report() == {"free_bytes": free[0], "reservations": {}}
        expect("below 20 GiB", lambda: ledger.reserve("small", "a", MIB))
        assert not ledger.root.exists()
        ledger.root.mkdir()
        assert ledger.report()["reservations"] == {}
        assert not list(ledger.root.iterdir())
        ledger.root.rmdir()
        if os.name == "nt":
            with patch.object(Path, "lstat", side_effect=AssertionError("Probed network path")):
                expect("local drive", lambda: audit(Path(r"\\example.invalid\share"), 5, 100))
        free[0] = FLOOR + 2 * CAP
        barrier = Barrier(2)
        def reserve(owner):
            barrier.wait()
            try:
                return ledger.reserve("same-task", owner, 300 * MIB, True)
            except ValueError as e:
                assert "512 MiB" in str(e)
                return None
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(reserve, ["a", "b"]))
        assert sum(x is not None for x in results) == 1
        row = next(x for x in results if x)
        lease, owner, scratch = row["lease"], row["owner"], Path(row["scratch"])
        assert not list(scratch.iterdir())
        expect("test slot", lambda: ledger.reserve("other", "c", MIB, True))
        expect("owner mismatch", lambda: ledger.release(lease, "intruder"))
        test_file = scratch / "dummy.txt"
        test_file.write_bytes(b"test")
        assert ledger.measure(lease, owner)["logical_bytes"] == 4
        expect("", lambda: ledger.release(lease, owner))
        assert test_file.read_bytes() == b"test"
        assert lease in ledger.report()["reservations"]
        alias = scratch / "linked.txt"
        os.link(test_file, alias)
        expect("Ambiguous scratch entry", lambda: ledger.measure(lease, owner))
        totals = audit(scratch, 5, 100)
        assert sum(x["logical_bytes"] for x in totals["top"]) == 4
        alias.unlink()
        if os.name != "nt":
            (scratch / "alias").symlink_to(root, target_is_directory=True)
            expect("reparse point refused", lambda: ledger.measure(lease, owner))
            assert audit(root, 5, 1000)["partial"]
            (scratch / "alias").unlink()
        free[0] = FLOOR - MIB
        assert not ledger.measure(lease, owner)["ok"]
        expect("below 20 GiB", lambda: ledger.reserve("another", "c", MIB))
        assert Ledger(root / "scratch", lambda: free[0]).report()["free_bytes"] == free[0]
        test_file.unlink()
        ledger.release(lease, owner)
        assert not ledger.report()["reservations"]
        assert not scratch.exists()
        free[0] = FLOOR + 20 * MIB
        expect("below 20 GiB", lambda: ledger.reserve("another", "c", 21 * MIB))
        protected = root / "keep.txt"
        protected.write_bytes(b"keep")
        cli = subprocess.check_output([sys.executable, "-B", str(Path(__file__).with_name("janitor.py")),
                                       "audit", str(root), "--seconds", "5"], text=True)
        assert json.loads(cli)["size_kind"] == "logical_bytes"
        assert protected.read_bytes() == b"keep"
        print("PASS: concurrent reservation (300+300 MiB with zero payload on admission), exclusive test slot, wrong owner, nonempty scratch protection, hard links, read-only reporting, free-space floor, release, CLI audit, unchanged protected file; peak dummy payload 4 bytes.")
        print("PASS: network path rejected before access." if os.name == "nt"
              else "PASS: symbolic link refused.")
        print("The test simulates free space and audits only its temporary files.")

if __name__ == "__main__":
    run()
