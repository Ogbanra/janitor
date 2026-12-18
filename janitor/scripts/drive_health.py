"""Read-only Windows drive-health triage; no volume walk or device self-test."""

import base64
import json
import os
from pathlib import Path
import re
import subprocess


EVENTS = {
    7: ("disk",),
    11: ("disk",),
    51: ("disk",),
    55: ("ntfs", "microsoft-windows-ntfs"),
    98: ("ntfs", "microsoft-windows-ntfs"),
    129: ("storahci", "stornvme", "storport", "microsoft-windows-storport",
          "iastora", "iastorac", "iastoravc", "iastorvd", "iastorv"),
    153: ("disk",),
    157: ("disk",),
}
LIMIT = 100
DRIVE = re.compile(r"[A-Za-z]:?")


def classify(sample, vendor_uncorrectable=None, sata_crc_delta=None):
    media, link, filesystem = [], [], []
    flags = []
    if any(isinstance(sample.get(key), int) and sample[key] > 0
           for key in ("read_uncorrected", "write_uncorrected")):
        media.append("Windows reports uncorrectable errors for the selected disk")
    if vendor_uncorrectable:
        media.append("The supplied matched vendor counter reports uncorrectable errors")
    if sata_crc_delta:
        link.append("The supplied matched SATA CRC counter increased")
    health = sample.get("health")
    if health in ("Warning", "Unhealthy"):
        flags.append("Windows reports disk health as " + health)
    for event in sample.get("events", []):
        number = event.get("id")
        provider = str(event.get("provider", "")).lower()
        if provider not in EVENTS.get(number, ()):
            continue
        if number in (55, 98):
            filesystem.append(number)
        else:
            flags.append("Unattributed Windows storage event " + str(number))
    if filesystem:
        flags.append("Unattributed Windows file-system event(s): " +
                     ", ".join(map(str, sorted(set(filesystem)))))
    complete = (sample.get("event_status") == "available"
                and health == "Healthy"
                and all(isinstance(sample.get(k), int) for k in
                        ("read_uncorrected", "write_uncorrected")))
    if media:
        state = "device_errors_reported"
        advice = "Copy irreplaceable files to separate physical storage first; verify your backup, then consider replacement or warranty. If critical files will not copy or the drive drops out, stop repeated attempts and consider professional recovery."
    elif link:
        state = "connection_suspected"
        advice = "Back up first. Afterward, on hardware you can safely service, shut down before checking or swapping the SATA data cable and port. A CRC increase suggests the connection path; it does not establish a cable fault."
    elif flags:
        state = "storage_warning_not_attributed" if health not in ("Warning", "Unhealthy") else "disk_health_warning"
        advice = "Preserve important data before further tests. For Windows log events, confirm the device and event time; driver, controller, power, file system and disk problems can overlap."
    elif not complete:
        state = "evidence_incomplete"
        advice = "Do not treat missing counters or inaccessible logs as zero. Check the correct drive in the manufacturer's utility without starting a surface scan."
    else:
        state = "no_warning_observed"
        advice = "No warning was observed in the available metadata. This is not an all-clear, a backup check, or permission to delete."
    return dict(state=state, hold_cleanup=state != "no_warning_observed",
                evidence=list(dict.fromkeys(media + link + flags)),
                advice=advice, telemetry_complete_for_this_check=complete,
                recent_event_counts_attribution="machine-wide; not mapped to drive",
                limits="Metadata only. No repair, firmware update, benchmark, or surface scan.")


def windows_sample(letter, days):
    timespan = days * 24 * 60 * 60 * 1000
    providers = {}
    for number, names in EVENTS.items():
        for name in names:
            providers.setdefault(name, []).append(number)
    selectors = []
    for name, ids in providers.items():
        conditions = " or ".join(f"EventID={number}" for number in ids)
        selectors.append(f"""<Select Path="System">*[System[Provider[@Name='{name}'] """
                         f"and ({conditions}) and TimeCreated[timediff(@SystemTime) &lt;= "
                         f"{timespan}]]]</Select>")
    event_filter = '<QueryList><Query Id="0" Path="System">' + "".join(selectors) + '</Query></QueryList>'
    script = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$part = @(Get-Partition -DriveLetter '__LETTER__')
if ($part.Count -ne 1) { throw 'Unable to map volume to one disk' }
$disk = Get-Disk -Number $part[0].DiskNumber
if ($null -eq $disk -or [string]$disk.BusType -notin @('ATA','SATA','NVMe','SAS','USB','SCSI')) {
    throw 'Unsupported or unknown volume-to-disk mapping'
}
$counter = $null
try { $counter = Get-StorageReliabilityCounter -Disk $disk } catch {}
$events = @()
$status = 'available'
[xml]$filter = @'
__EVENT_FILTER__
'@
try {
    $events = @(Get-WinEvent -FilterXml $filter -MaxEvents __LIMIT__ |
        ForEach-Object { @{id = $_.Id; provider = $_.ProviderName} })
} catch {
    if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') {
        $status = 'unavailable'
    }
}
@{
    health = [string]$disk.HealthStatus
    bus_type = [string]$disk.BusType
    disk_number_current = $disk.Number
    read_uncorrected = $counter.ReadErrorsUncorrected
    write_uncorrected = $counter.WriteErrorsUncorrected
    event_status = $status
    events = @($events)
    event_cap_reached = ($events.Count -ge __LIMIT__)
} | ConvertTo-Json -Depth 5 -Compress
""".replace("__LETTER__", letter).replace("__EVENT_FILTER__", event_filter).replace("__LIMIT__", str(LIMIT))
    root = os.environ.get("SystemRoot")
    if not root or not Path(root).is_absolute():
        raise RuntimeError("Windows system directory unavailable")
    executable = Path(root) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        proc = subprocess.run([str(executable), "-NoLogo", "-NoProfile", "-NonInteractive",
                               "-EncodedCommand", encoded], capture_output=True,
                              encoding="utf-8-sig", timeout=20, check=True)
        sample = json.loads(proc.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as err:
        raise RuntimeError("Windows metadata unavailable; not a clean health result; do not elevate or retry automatically") from err
    return sample


def health(drive, days, vendor_uncorrectable=None, sata_crc_delta=None):
    if not DRIVE.fullmatch(drive) or not 1 <= days <= 30:
        raise ValueError("Supply one local drive letter and a 1–30 day window")
    if any(n is not None and n < 0 for n in (vendor_uncorrectable, sata_crc_delta)):
        raise ValueError("Device counters must be nonnegative")
    if os.name != "nt":
        raise RuntimeError("Drive-health metadata requires Windows; no file scan was attempted")
    letter = drive[0].upper()
    sample = windows_sample(letter, days)
    result = classify(sample, vendor_uncorrectable, sata_crc_delta)
    counts = {}
    for event in sample.pop("events"):
        if str(event.get("provider", "")).lower() in EVENTS.get(event.get("id"), ()):
            key = str(event["id"])
            counts[key] = counts.get(key, 0) + 1
    return dict(drive=letter + ":", event_days=days, machine_event_counts=counts,
                **sample, **result)
