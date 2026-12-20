import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from skillpack import bundle
from skillpack.store import deploy, rollback, status


APP = Path(__file__).resolve().parents[1]


class ChangesTests(unittest.TestCase):
    def pack(self, version, files):
        skill = (
            "---\nname: demo\ndescription: Changes test\nmetadata:\n  version: "
            + version
            + "\n---\n\n# Demo\n"
        ).encode()
        files = {"SKILL.md": skill, **files}
        manifest = {
            "format": 1,
            "name": "demo",
            "version": version,
            "files": {path: hashlib.sha256(data).hexdigest() for path, data in files.items()},
        }
        return manifest, files

    def archive(self, path, manifest, files):
        path.write_bytes(bundle.encode(manifest, files))

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "skillpack", *map(str, args)],
            cwd=str(APP),
            text=True,
            capture_output=True,
            check=False,
        )

    def test_receipts_without_changes_are_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            m1, f1 = self.pack("1.0.0", {"same.txt": b"same"})
            first = deploy(root, m1, f1)
            self.assertNotIn("changes", first)
            m2, f2 = self.pack("2.0.0", {"same.txt": b"same"})
            upgraded = deploy(root, m2, f2, upgrade=True)
            self.assertNotIn("changes", upgraded)
            restored = rollback(root, "demo")
            self.assertNotIn("changes", restored)

    def test_upgrade_and_rollback_report_directional_counts_and_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            m1, f1 = self.pack(
                "1.0.0", {"same.txt": b"same", "changed.txt": b"old", "removed.txt": b"gone"}
            )
            deploy(root, m1, f1)
            m2, f2 = self.pack(
                "2.0.0", {"same.txt": b"same", "changed.txt": b"new", "added.txt": b"new"}
            )

            counts = deploy(root, m2, f2, upgrade=True, dry_run=True, changes="counts")
            self.assertEqual(
                counts["changes"],
                {"from_version": "1.0.0", "to_version": "2.0.0", "added": 1,
                 "removed": 1, "modified": 2, "unchanged": 1},
            )
            self.assertNotIn("files", counts["changes"])
            self.assertEqual(status(root, "demo")["version"], "1.0.0")

            details = deploy(root, m2, f2, upgrade=True, dry_run=True, changes="files")
            self.assertEqual(
                details["changes"]["files"],
                {"added": ["added.txt"], "removed": ["removed.txt"],
                 "modified": ["SKILL.md", "changed.txt"]},
            )
            self.assertEqual(details["changes"]["from_version"], "1.0.0")
            self.assertEqual(details["changes"]["to_version"], "2.0.0")
            self.assertEqual(status(root, "demo")["version"], "1.0.0")

            deploy(root, m2, f2, upgrade=True)
            reverse = rollback(root, "demo", dry_run=True, changes="counts")
            self.assertEqual(reverse["changes"]["from_version"], "2.0.0")
            self.assertEqual(reverse["changes"]["to_version"], "1.0.0")
            self.assertEqual(
                {key: reverse["changes"][key] for key in ("added", "removed", "modified", "unchanged")},
                {"added": 1, "removed": 1, "modified": 2, "unchanged": 1},
            )
            self.assertEqual(status(root, "demo")["version"], "2.0.0")

    def test_changes_reject_invalid_modes_writes_and_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            m1, f1 = self.pack("1.0.0", {"one.txt": b"one"})
            deploy(root, m1, f1)
            m2, f2 = self.pack("2.0.0", {"one.txt": b"two"})
            for mode in ("bad", "Counts", "files "):
                with self.assertRaises(ValueError):
                    deploy(root, m2, f2, upgrade=True, dry_run=True, changes=mode)
            with self.assertRaises(ValueError):
                deploy(root, m2, f2, upgrade=True, changes="counts")
            with self.assertRaises(ValueError):
                deploy(root, m1, f1, changes="counts")
            with self.assertRaises(ValueError):
                rollback(root, "demo", changes="counts")
            self.assertEqual(status(root, "demo")["version"], "1.0.0")

    def test_changes_fail_closed_on_snapshot_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            m1, f1 = self.pack("1.0.0", {"one.txt": b"one"})
            deploy(root, m1, f1)
            (root / "demo" / "versions" / "1.0.0" / "one.txt").write_bytes(b"drift")
            m2, f2 = self.pack("2.0.0", {"one.txt": b"two"})
            with self.assertRaises(ValueError):
                deploy(root, m2, f2, upgrade=True, dry_run=True, changes="counts")

    def test_alternate_upgrade_after_rollback_uses_active_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = self.pack("1.0.0", {"keep.md": b"one"})
            second = self.pack("2.0.0", {"other.md": b"two"})
            third = self.pack("3.0.0", {"keep.md": b"one", "more.md": b"three"})
            deploy(root, *first)
            deploy(root, *second, upgrade=True)
            rollback(root, "demo")
            deploy(root, *third, upgrade=True)
            before = status(root, "demo")
            with self.assertRaises(ValueError):
                rollback(root, "demo", changes="files")
            detail = rollback(root, "demo", dry_run=True, changes="files")["changes"]
            self.assertEqual((detail["from_version"], detail["to_version"]), ("3.0.0", "1.0.0"))
            self.assertEqual(detail["files"]["removed"], ["more.md"])
            self.assertEqual(detail["files"]["added"], [])
            self.assertEqual(detail["unchanged"], 1)
            self.assertEqual(status(root, "demo"), before)
            # Even an inactive snapshot outside the rollback stack must be verified.
            (root / "demo/versions/2.0.0/other.md").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "snapshot file set changed"):
                rollback(root, "demo", dry_run=True, changes="files")


    def test_cli_changes_and_install_restriction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            v1, f1 = self.pack("1.0.0", {"one.txt": b"one"})
            v2, f2 = self.pack("2.0.0", {"one.txt": b"two", "two.txt": b"two"})
            a1, a2 = root / "v1.zip", root / "v2.zip"
            self.archive(a1, v1, f1)
            self.archive(a2, v2, f2)
            self.assertEqual(self.run_cli("install", a1, "--root", root / "store").returncode, 0)
            result = self.run_cli(
                "upgrade", a2, "--root", root / "store", "--dry-run", "--changes", "files"
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(
                payload["changes"]["files"],
                {"added": ["two.txt"], "removed": [], "modified": ["SKILL.md", "one.txt"]},
            )
            self.assertEqual(status(root / "store", "demo")["version"], "1.0.0")
            rejected = self.run_cli("install", a1, "--root", root / "other", "--changes", "counts")
            self.assertNotEqual(rejected.returncode, 0)


if __name__ == "__main__":
    unittest.main()
