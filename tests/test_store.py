import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from skillpack.store import deploy, rollback, status


class StoreTests(unittest.TestCase):
    def pack(self, version="1.0.0", text=b"one"):
        skill = (
            "---\nname: demo\ndescription: Test skill\nmetadata:\n  version: "
            + version
            + "\n---\n\n"
            + text.decode("utf-8")
        ).encode("utf-8")
        files = {"SKILL.md": skill, "docs/readme.txt": b"help"}
        return {
            "format": 1,
            "name": "demo",
            "version": version,
            "files": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()},
        }, files

    def test_deploy_upgrade_rollback_and_status(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            m, f = self.pack()
            self.assertTrue(deploy(root, m, f)["path"].endswith("1.0.0"))
            m2, f2 = self.pack("2.0.0", b"two")
            out = deploy(root, m2, f2, upgrade=True)
            self.assertEqual(out["previous"], "1.0.0")
            self.assertEqual(status(root, "demo")["version"], "2.0.0")
            self.assertEqual(rollback(root, "demo")["version"], "1.0.0")
            self.assertEqual(status(root, "demo")["version"], "1.0.0")

    def test_continuous_rollback_then_upgrade_and_same_version_content_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for v, body in (("1.0.0", b"one"), ("2.0.0", b"two"), ("3.0.0", b"three")):
                m, f = self.pack(v, body)
                deploy(root, m, f, upgrade=v != "1.0.0")
            self.assertEqual(rollback(root, "demo")["version"], "2.0.0")
            self.assertEqual(rollback(root, "demo")["version"], "1.0.0")
            m, f = self.pack("2.0.0", b"two")
            self.assertEqual(deploy(root, m, f, upgrade=True)["version"], "2.0.0")
            m_bad, f_bad = self.pack("2.0.0", b"different")
            with self.assertRaises(ValueError):
                deploy(root, m_bad, f_bad, upgrade=True)

    def test_rejects_traversal_downgrade_and_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            m, f = self.pack()
            self.assertEqual(list(root.iterdir()), [])
            deploy(root, m, f, dry_run=True)
            self.assertEqual(list(root.iterdir()), [])
            bad = dict(m, files=dict(m["files"], **{"../x": "bad"}))
            with self.assertRaises(ValueError):
                deploy(root, bad, f)
            deploy(root, m, f)
            with self.assertRaises(ValueError):
                deploy(root, m, f, upgrade=True)

    def test_detects_file_drift_and_lock(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            m, f = self.pack()
            deploy(root, m, f)
            (root / "demo" / "versions" / "1.0.0" / "SKILL.md").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                status(root, "demo")

    def test_detects_links_and_unlisted_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            m, f = self.pack()
            deploy(root, m, f)
            snap = root / "demo" / "versions" / "1.0.0"
            (snap / "extra.txt").write_bytes(b"unexpected")
            with self.assertRaises(ValueError):
                status(root, "demo")
            (snap / "extra.txt").unlink()
            (snap / "link.txt").symlink_to(snap / "SKILL.md")
            with self.assertRaises(ValueError):
                status(root, "demo")

    def test_failed_save_preserves_previous_version(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            m, f = self.pack()
            deploy(root, m, f)
            m2, f2 = self.pack("2.0.0", b"two")
            with mock.patch("skillpack.store._save", side_effect=OSError("mock")):
                with self.assertRaises(ValueError):
                    deploy(root, m2, f2, upgrade=True)
            self.assertEqual(status(root, "demo")["version"], "1.0.0")


if __name__ == "__main__":
    unittest.main()
