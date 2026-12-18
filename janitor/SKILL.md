---
name: janitor
description: Protect Windows free space for coding and media tasks. Use before Windows writes, testing or delegation, before reporting a deliverable complete, or when asked to run Janitor or check disk space or storage health.
---

# Janitor

Quality is never traded for disk space. Do not reduce resolution, bitrate, test coverage, compatibility, deployment packaging, or rollback quality to meet a limit. Stop and report the constraint if there is no equivalent smaller method.

## Before writing or assigning work

- Confirm that this session can access the user's chosen Windows PC. Never scan a cloud drive as a substitute. Check free space on every affected drive, including C: when tests or caches may write there.
- Lead is the storage coordinator. Give all workers the same Janitor task ID, existing isolated test setup and shared budget; don't create a worker just to watch disk. Run disk-heavy steps sequentially if the workers cannot share the same ledger.
- The C: temporary cap is 512 MiB per task across workers, builds, downloads, test data, caches and logs. Preserve at least 20 GiB free. Use the guard to request an allowance before every C: scratch write/change; record the exact path, owner and intended size, and recheck during long jobs. A reservation gates cooperating workers, not external programs. Redirect unavoidable tool cache/log/temp paths into the task's registered scratch or stop before launching an unbounded tool. Do not silently move the workload to another drive.
- Never copy an entire game, mods folder, project, personal data or asset library. Reuse one isolated test setup and take an exclusive test lock, one test at a time. Read originals, stage only required files, avoid frame dumps, duplicate archives, repeated downloads and unbounded logs. Preserve live installs and saves unless explicitly asked to install.

## Finish or cancel every task

- In a finally/closeout step after workers stop, measure observed peak and current scratch usage, compare finished outputs to the expected files and track any abandoned temporary paths. Protect untouched originals, sources, mods, scenes, cards, settings, test evidence, final installers/media and known-good rollback versions. Never change, resize, re-encode, compress, archive, rename or replace protected work just to save space.
- Only remove exact, task-owned temporary files with verified provenance, no dependencies, no live process writing them, no hardlink/reparse/OneDrive ambiguity, and explicit authority for that removal. Restore temporary test changes. Never use age, filename extension, hash match, or folder name alone to authorize deletion. Never recursively delete a blanket folder, call a general cleaner, empty the Recycle Bin, or remove from synced storage. Unknown items or stale records are candidates for review only.
- This version of the guard never deletes files. The lead can separately close out known scratch it personally created, within the scope above; ask before any destructive or ambiguous action. Do not release a reservation until owned scratch is empty; stop leases and release state only after workers stop. If access is denied or paths cannot be verified, leave them alone.
- Report C: free before/after, actual reclaimed space (not estimated file sizes), peak observed usage (or unmeasured), and remaining temporary paths and sizes. A finish checklist runs only when the workflow loads this skill or an authorized completion hook calls it. Do not pretend a hook is installed.

## Drive-health triage

- If an affected drive is already suspected of failing (uncorrectable reads, bad-block warnings, disconnects), **pause cleanup and scans** there. Prioritize copying irreplaceable work to a different healthy physical drive and verify copies. If a critical file will not copy or the device disappears, avoid repeated attempts and discuss recovery. Never try to resolve health warnings by deleting files or freeing space.
- For an explicitly in-scope Windows drive, run the read-only metadata command in [the guard reference](references/use.md#drive-health). Do not access a drive the user excluded, and do not substitute another machine. Use the reported drive mapping and counters only as Windows exposes them; current disk numbers cannot safely identify historical events. Machine-wide events are clues, not a per-drive diagnosis. Missing values, a healthy summary, zero counters, or no recent events are not an all-clear. Remember earlier device-specific uncorrectable errors even when new events are absent.
- Treat drive-side uncorrectable errors differently from rising matched SATA CRC errors. Uncorrectable errors warrant backup and planning replacement or warranty; CRC increases can indicate a link issue. Controller resets, I/O retries, and filesystem warnings do not prove a specific driver, cable, or disk fault. Back up before troubleshooting. This check never installs or updates anything, requests elevation automatically, benchmarks, scans surfaces, or repairs.

## Manual invocation

- For a free-space check on C:, use the read-only `report` command. For a requested health check, use `health` with the selected drive. Do not walk folders unless the user asks.
- For a folder review, run `audit` only on the named local folder. Report logical sizes and any skipped items. Keep a review read-only. Do not infer that a large file is disposable.
- For cleanup, limit removal to verified, authorized temporary files. Leave ambiguous files in place and explain why.

See the [command guide](references/use.md). Work inline. No background watcher is required.
