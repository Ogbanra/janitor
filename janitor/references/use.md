# Janitor command guide

Use an existing Python 3.8 or later installation. Run the commands in PowerShell from the installed Janitor folder. If your Python command is `python`, use it in place of `py -3`. Do not install software automatically. Without Python, you can review usage with Windows Storage, but Janitor cannot manage reservations.

## Set up

Copy the inner `janitor` folder to `%USERPROFILE%\.agents\skills` on the Windows computer running Codex. See [Build skills](https://learn.chatgpt.com/docs/build-skills). Check for an existing installation before copying. Open a new local session and type `$janitor`. Restart Codex if the skill does not appear.

To use Janitor for every local task, you can append the contents of `AGENTS.janitor.md` to the active user instructions under `$CODEX_HOME`. The usual file is `~/.codex/AGENTS.md`. If `AGENTS.override.md` is active, use that file instead. Preserve existing instructions and the user's budget.

The finish checklist applies when Codex loads the instructions. If a task ends abruptly, review stale reservations and the recovery plan on the next run. Janitor installs no hook. Avoid attaching deletion to a [Codex Stop hook](https://learn.chatgpt.com/docs/hooks). A turn can end while work is still in progress.

## Read-only commands

Check free space on C: and view existing reservations.

~~~powershell
py -3 -B scripts/janitor.py report
~~~

To review a single folder, set `$ApprovedFolder` to its full local path. The audit skips junctions and other reparse points.

~~~powershell
py -3 -B scripts/janitor.py audit "$ApprovedFolder"
~~~

## Share a budget

1. Give all workers on the task the same task ID and each worker a distinct name. To reserve 300 MiB for a test, run `py -3 -B scripts/janitor.py reserve example-build worker1 300 --test-slot`. Omit `--test-slot` for work that does not need the shared test slot.
2. Give the worker its returned scratch path and lease ID. Direct temporary output there. If a reservation fails, pause the job and keep the ledger intact.
3. Replace `LEASE` with the returned ID. Run `py -3 -B scripts/janitor.py measure LEASE worker1` during the job and again when it finishes. If `ok` is false, stop writes safely and report the problem.
4. After the worker stops, verify the deliverable and remove only authorized, disposable scratch from that task. Run `py -3 -B scripts/janitor.py release LEASE worker1`. This removes only an empty leased directory. If files remain or inspection fails, keep the reservation and report the exact paths.

The ledger covers temporary storage on C: only. Get permission before moving work to another drive. Check free space there first and include it in the task plan. Keep essential logs and record how to undo any changes to the test setup.

## What is enforced

For callers that use the guard, serialized reservation admission prevents the total for the same task exceeding 512 MiB, checks C: headroom conservatively against outstanding reservations, and admits only one simultaneous test-slot lease. A same-user file lock coordinates all cooperating callers using the same Windows profile root. A logical-size check flags unplanned growth; it is not a hard write quota, OS monitor, or measurement of physical allocation. It cannot account for writes that bypass it, disks hidden by permissions, or file sizes between checks. If Windows is below the floor and no ledger exists, use audit instead of initializing it. Do not use this guard as a security boundary against untrusted writers.

The bounded audit skips reparse points including junctions and possibly cloud placeholders, reports unreadable/omitted areas as partial, and does not read content. All size rankings are logical bytes, not guaranteed reclaimable space. Never infer permission to delete a duplicate based on name, a hash, or a disk scan. Audit before planning moves; protected data is left unchanged.

## Run the bundled tests

From the installed skill folder, run both commands in PowerShell.

~~~powershell
py -3 -B scripts/test_janitor.py
py -3 -B scripts/test_drive_health.py
~~~

The storage test creates a small temporary folder and simulates the free-space limit. It checks concurrent reservations, the shared test slot, file links, and the read-only commands. The health tests use simulated Windows responses. The non-Windows test skips on Windows.

## Drive health

Run `py -3 -B scripts/janitor.py health C: --days 14` for a single explicitly approved Windows drive. Replace C: only with an in-scope drive. Windows PowerShell reads the current disk mapping, available storage reliability counters, and a bounded System event query; the command never walks directories or scans sectors. Missing data is visible as `null`, and an unavailable event query or a capped sample needs caution. No serial numbers, file contents, usernames, or raw event messages are printed. Recent events are machine-wide and not assigned to the selected drive merely because today's disk number looks similar.

If you already have the manufacturer's data for the **same physical disk**, optionally pass `--vendor-uncorrectable COUNT`. For SATA CRC, use `--sata-crc-delta INCREASE` only with a verified increase between two readings on that disk, not a lifetime count. Those two optional numbers are supplied by you; Windows does not expose all vendor attributes. Never copy counters from a different drive. `hold_cleanup` means leave that drive alone and investigate or protect data first; when false, normal permission and scope checks still apply. The skill honors this recommendation; it is not an OS control over other processes.

Windows references: [Get-Partition](https://learn.microsoft.com/en-us/powershell/module/storage/get-partition), [Get-StorageReliabilityCounter](https://learn.microsoft.com/en-us/powershell/module/storage/get-storagereliabilitycounter), [storage event troubleshooting](https://learn.microsoft.com/en-us/troubleshoot/windows-server/backup-and-storage/troubleshoot-data-corruption-and-disk-errors).
