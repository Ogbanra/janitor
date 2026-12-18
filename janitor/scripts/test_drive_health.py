import base64
import json
import os
import subprocess
import sys
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET
from unittest.mock import patch

sys.dont_write_bytecode = True
import drive_health


def sample(**kwargs):
    return dict({"health": "Healthy", "event_status": "available",
                 "read_uncorrected": 0, "write_uncorrected": 0, "events": []}, **kwargs)


class DriveHealthTest(unittest.TestCase):
    def test_clean_summary_not_guarantee(self):
        result = drive_health.classify(sample())
        self.assertEqual(result["state"], "no_warning_observed")
        self.assertIn("not an all-clear", result["advice"])

    def test_uncorrectable_trumps_good_summary_and_crc(self):
        for result in (drive_health.classify(sample(read_uncorrected=4), sata_crc_delta=5),
                       drive_health.classify(sample(), vendor_uncorrectable=9)):
            self.assertEqual(result["state"], "device_errors_reported")
            self.assertTrue(result["hold_cleanup"])

    def test_rising_crc_and_uncorrectable_zero_distinct(self):
        result = drive_health.classify(sample(), sata_crc_delta=2)
        self.assertEqual(result["state"], "connection_suspected")

    def test_missing_not_zero(self):
        for data in (sample(read_uncorrected=None), sample(event_status="unavailable")):
            self.assertEqual(drive_health.classify(data)["state"], "evidence_incomplete")

    def test_read_errors_not_inferred_from_disk_number(self):
        for number, provider in ((7, "disk"), (129, "storahci"), (55, "Ntfs"), (153, "disk")):
            data = sample(events=[dict(id=number, provider=provider, disk_number_current=3)])
            result = drive_health.classify(data)
            self.assertEqual(result["state"], "storage_warning_not_attributed")
            self.assertTrue(result["hold_cleanup"])

    def test_wrong_event_provider_ignored(self):
        data = sample(events=[dict(id=7, provider="Kernel-General")])
        self.assertEqual(drive_health.classify(data)["state"], "no_warning_observed")

    def test_native_disk_warning(self):
        self.assertEqual(drive_health.classify(sample(health="Warning"))["state"], "disk_health_warning")

    def test_rejects_path_and_bad_ranges_before_query(self):
        for drive, days in (("R:\\new", 14), ("A", 0), ("B", 31)):
            with self.assertRaises(ValueError):
                drive_health.health(drive, days)

    def test_collection_command_local_readonly(self):
        mock_root = str(Path(__file__).resolve().parent / "mock-windows")
        with patch.dict(os.environ, {"SystemRoot": mock_root}), \
             patch.object(drive_health.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps(sample()), "")
            result = drive_health.windows_sample("Q", 14)
            self.assertEqual(result, sample())
            args, kwargs = run.call_args
            self.assertEqual(kwargs["timeout"], 20)
            self.assertNotIn("shell", kwargs)
            script = base64.b64decode(args[0][-1]).decode("utf-16-le")
            self.assertIn("Get-Partition -DriveLetter 'Q'", script)
            self.assertIn("Get-StorageReliabilityCounter -Disk $disk", script)
            self.assertIn("Get-WinEvent -FilterXml $filter", script)
            event_filter = script.split("[xml]$filter = @'\n", 1)[1].split("\n'@", 1)[0]
            queries = ET.fromstring(event_filter).findall("./Query/Select")
            self.assertTrue(all(x.attrib["Path"] == "System" for x in queries))
            self.assertIn("EventID=7", queries[0].text)
            self.assertIn("<= 1209600000", queries[0].text)
            self.assertIn("-MaxEvents 100", script)
            self.assertNotIn("Remove-", script)
            self.assertNotIn("Get-ChildItem", script)
            self.assertNotIn("Repair-", script)
            self.assertNotIn("Reset-", script)
            self.assertNotIn("Update-", script)

    @unittest.skipIf(os.name == "nt", "Do not query hardware in the offline tests")
    def test_command_not_available_on_non_windows(self):
        path = Path(__file__).with_name("janitor.py")
        proc = subprocess.run([sys.executable, "-B", str(path), "health", "C:"],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("requires Windows", json.loads(proc.stderr)["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
