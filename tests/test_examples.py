"""Independent black-box acceptance for the Skillpack examples."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
EXAMPLES = APP / "examples"


class IndependentAcceptance(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "skillpack", *map(str, args)],
            cwd=str(APP),
            text=True,
            capture_output=True,
            check=False,
        )

    def json_ok(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        value = json.loads(result.stdout)
        self.assertIsInstance(value, dict)
        return value

    def pack(self, source, output, samples=None):
        samples = samples or EXAMPLES / "samples"
        result = self.run_cli(
            "pack", source, "--rules", EXAMPLES / "rules.json", "--samples", samples, "-o", output
        )
        return self.json_ok(result)

    def test_install_probe_upgrade_probe_rollback_probe(self):
        with tempfile.TemporaryDirectory(prefix="skillpack-independent-") as temp:
            work = Path(temp)
            v1_zip, v2_zip, store = work / "v1.zip", work / "v2.zip", work / "store"
            p1 = self.pack(EXAMPLES / "v1", v1_zip)
            p2 = self.pack(EXAMPLES / "v2", v2_zip)
            self.assertEqual(
                (p1["name"], p1["version"], p1["sample_files"]), ("gallery-label", "1.0.0", 2)
            )
            self.assertEqual(
                (p2["name"], p2["version"], p2["sample_files"]), ("gallery-label", "1.1.0", 2)
            )

            installed = self.json_ok(self.run_cli("install", v1_zip, "--root", store))
            self.assertEqual(installed["version"], "1.0.0")
            probe1 = self.json_ok(
                self.run_cli("probe", "gallery-label", "--root", store, "--expect", "1.0.0")
            )
            self.assertEqual(probe1["output"], "Sample Vessel — 1888\nBy Taylor Reed")

            upgraded = self.json_ok(self.run_cli("upgrade", v2_zip, "--root", store))
            self.assertEqual((upgraded["version"], upgraded["previous"]), ("1.1.0", "1.0.0"))
            probe2 = self.json_ok(
                self.run_cli("probe", "gallery-label", "--root", store, "--expect", "1.1.0")
            )
            self.assertEqual(
                probe2["output"], "Sample Vessel (1888) — Taylor Reed\nExhibit label | English"
            )

            rolled = self.json_ok(self.run_cli("rollback", "gallery-label", "--root", store))
            self.assertEqual((rolled["version"], rolled["rolled_back_from"]), ("1.0.0", "1.1.0"))
            probe3 = self.json_ok(
                self.run_cli("probe", "gallery-label", "--root", store, "--expect", "1.0.0")
            )
            self.assertEqual(probe3["output"], "Sample Vessel — 1888\nBy Taylor Reed")

    def test_modified_old_archive_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="skillpack-bad-old-") as temp:
            work = Path(temp)
            original = work / "v1.zip"
            self.pack(EXAMPLES / "v1", original)
            changed = work / "changed-old.zip"
            with zipfile.ZipFile(original) as source, zipfile.ZipFile(changed, "w") as target:
                for item in source.infolist():
                    data = source.read(item.filename)
                    if item.filename == "SKILL.md":
                        data += b"\nchanged after packing\n"
                    target.writestr(item, data)
            result = self.run_cli("verify", changed, "--rules", EXAMPLES / "rules.json")
            self.assertNotEqual(result.returncode, 0)

    def test_probe_version_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="skillpack-mismatch-") as temp:
            store = Path(temp) / "store"
            archive = Path(temp) / "v1.zip"
            self.pack(EXAMPLES / "v1", archive)
            self.json_ok(self.run_cli("install", archive, "--root", store))
            result = self.run_cli("probe", "gallery-label", "--root", store, "--expect", "9.9.9")
            self.assertNotEqual(result.returncode, 0)

    def test_missing_sample_or_reference_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="skillpack-missing-") as temp:
            work = Path(temp)
            missing_samples = work / "missing-samples"
            result = self.run_cli(
                "pack",
                EXAMPLES / "v1",
                "--rules",
                EXAMPLES / "rules.json",
                "--samples",
                missing_samples,
                "-o",
                work / "missing-samples.zip",
            )
            self.assertNotEqual(result.returncode, 0)

            source = work / "no-reference"
            shutil.copytree(EXAMPLES / "v1", source)
            (source / "references" / "legacy.md").unlink()
            result = self.run_cli(
                "pack",
                source,
                "--rules",
                EXAMPLES / "rules.json",
                "--samples",
                EXAMPLES / "samples",
                "-o",
                work / "missing-reference.zip",
            )
            self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
