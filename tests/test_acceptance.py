"""Black-box acceptance tests for the skillpack command line interface.

The fixture is intentionally created at runtime.  No repository, network, or
real skill data is needed to run this module.
"""

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

APP = Path(__file__).resolve().parents[1]


class SkillpackAcceptance(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="skillpack-")
        self.root = Path(self.tmp.name)
        self.source = self.root / "tea-notes-v1"
        self._write_skill(self.source, "1.0.0", "first release")
        self.rules = self.root / "rules.json"
        self.rules.write_text(
            json.dumps({"alice@example.invalid": "sample-contact", "PRIVATE_MARKER": "REDACTED"}),
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def _write_skill(self, path, version, note, include_private=True):
        (path / "references").mkdir(parents=True, exist_ok=True)
        (path / "data").mkdir(exist_ok=True)
        description = "Record and review tea tasting notes."
        private = (
            "contact alice@example.invalid PRIVATE_MARKER" if include_private else "contact omitted"
        )
        (path / "SKILL.md").write_text(
            "---\n"
            "name: tea-notes\n"
            "description: " + description + "\n"
            "version: " + version + "\n"
            "---\n\n"
            "# Tea Notes\n\n" + note + "\n" + private + "\n",
            encoding="utf-8",
        )
        (path / "references" / "guide.md").write_text(
            "# Guide\nUse the tasting vocabulary and keep the cup notes short.\n\n"
            "[Tasting data](../data/tastings.csv)\n",
            encoding="utf-8",
        )
        (path / "data" / "tastings.csv").write_text(
            "tea,score\noolong,5\nblack,4\n", encoding="utf-8"
        )
        (path / "data" / "labels.json").write_text(
            json.dumps({"tags": ["floral", "roasted"]}), encoding="utf-8"
        )

    def _run(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "skillpack", *map(str, args)],
            cwd=str(APP),
            text=True,
            capture_output=True,
            check=False,
        )

    def _json(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        try:
            value = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            self.fail("successful command did not return JSON: {}".format(exc))
        self.assertIsInstance(value, dict)
        return value

    def _pack(self, source=None, output=None, rules=True):
        source = source or self.source
        output = output or self.root / (Path(source).name + ".zip")
        command = ["pack", source, "-o", output]
        if rules:
            command.extend(["--rules", self.rules])
        result = self._run(*command)
        payload = self._json(result)
        self.assertEqual(payload.get("name"), "tea-notes")
        self.assertEqual(payload.get("version"), "1.0.0" if "v1" in str(source) else "2.0.0")
        self.assertTrue(output.is_file())
        return output

    def test_pack_is_flat_complete_and_rules_are_external(self):
        archive = self._pack()
        with zipfile.ZipFile(archive) as zf:
            names = set(zf.namelist())
            self.assertIn("SKILL.md", names)
            self.assertIn("manifest.json", names)
            self.assertIn("references/guide.md", names)
            self.assertIn("data/tastings.csv", names)
            self.assertIn("data/labels.json", names)
            self.assertTrue(
                all(not name.startswith("/") and ".." not in Path(name).parts for name in names)
            )
            content = b"".join(zf.read(name) for name in names)
            self.assertNotIn(b"alice@example.invalid", content)
            self.assertNotIn(b"PRIVATE_MARKER", content)
            self.assertIn(b"../data/tastings.csv", zf.read("references/guide.md"))
            manifest = json.loads(zf.read("manifest.json"))
            self.assertEqual(manifest.get("name"), "tea-notes")
            self.assertEqual(manifest.get("version"), "1.0.0")

    def test_dry_run_does_not_write_archive_or_install(self):
        archive = self.root / "dry.zip"
        result = self._run("pack", self.source, "-o", archive, "--rules", self.rules, "--dry-run")
        payload = self._json(result)
        self.assertEqual(payload.get("name"), "tea-notes")
        self.assertFalse(archive.exists())
        install_root = self.root / "install"
        result = self._run("install", self._pack(), "--root", install_root, "--dry-run")
        self._json(result)
        self.assertFalse(install_root.exists())

    def test_verify_detects_mutation_and_missing_required_members(self):
        archive = self._pack()
        self._json(self._run("verify", archive, "--rules", self.rules))
        changed = self.root / "changed.zip"
        with zipfile.ZipFile(archive) as src, zipfile.ZipFile(changed, "w") as dst:
            for info in src.infolist():
                data = src.read(info.filename)
                if info.filename == "references/guide.md":
                    data += b"\nchanged"
                dst.writestr(info, data)
        self.assertNotEqual(self._run("verify", changed, "--rules", self.rules).returncode, 0)
        broken_link = self.root / "broken-link.zip"
        with zipfile.ZipFile(archive) as src, zipfile.ZipFile(broken_link, "w") as dst:
            for info in src.infolist():
                data = src.read(info.filename)
                if info.filename == "references/guide.md":
                    data = data.replace(b"../data/tastings.csv", b"../data/missing.csv")
                dst.writestr(info, data)
        self.assertNotEqual(self._run("verify", broken_link, "--rules", self.rules).returncode, 0)
        missing = self.root / "missing.zip"
        with zipfile.ZipFile(archive) as src, zipfile.ZipFile(missing, "w") as dst:
            for info in src.infolist():
                if info.filename != "SKILL.md":
                    dst.writestr(info, src.read(info.filename))
        self.assertNotEqual(self._run("verify", missing, "--rules", self.rules).returncode, 0)

    def test_install_status_upgrade_and_rollback_restore_files(self):
        v1 = self._pack()
        v2_source = self.root / "tea-notes-v2"
        self._write_skill(v2_source, "2.0.0", "second release", include_private=False)
        v2 = self._pack(v2_source, self.root / "v2.zip", rules=False)
        install_root = self.root / "installed"
        self._json(self._run("install", v1, "--root", install_root))
        status1 = self._json(
            self._run("status", "tea-notes", "--root", install_root, "--show-path")
        )
        self.assertEqual(status1.get("name"), "tea-notes")
        self.assertEqual(status1.get("version"), "1.0.0")
        self.assertTrue(Path(status1["path"], "SKILL.md").is_file())
        self._json(self._run("upgrade", v2, "--root", install_root, "--dry-run"))
        still_v1 = self._json(
            self._run("status", "tea-notes", "--root", install_root, "--show-path")
        )
        self.assertEqual(still_v1.get("version"), "1.0.0")
        self._json(self._run("upgrade", v2, "--root", install_root))
        status2 = self._json(
            self._run("status", "tea-notes", "--root", install_root, "--show-path")
        )
        self.assertEqual(status2.get("version"), "2.0.0")
        self.assertIn(
            "second release", Path(status2["path"], "SKILL.md").read_text(encoding="utf-8")
        )
        self._json(self._run("rollback", "tea-notes", "--root", install_root, "--dry-run"))
        still_v2 = self._json(
            self._run("status", "tea-notes", "--root", install_root, "--show-path")
        )
        self.assertEqual(still_v2.get("version"), "2.0.0")
        self._json(self._run("rollback", "tea-notes", "--root", install_root))
        restored = self._json(
            self._run("status", "tea-notes", "--root", install_root, "--show-path")
        )
        self.assertEqual(restored.get("version"), "1.0.0")
        self.assertIn(
            "first release", Path(restored["path"], "SKILL.md").read_text(encoding="utf-8")
        )
        self.assertTrue(Path(restored["path"], "references", "guide.md").is_file())
        self.assertTrue(Path(restored["path"], "data", "tastings.csv").is_file())

    def test_same_name_different_version_is_not_a_new_skill(self):
        v1 = self._pack()
        v2_source = self.root / "tea-notes-v2"
        self._write_skill(v2_source, "2.0.0", "second release", include_private=False)
        v2 = self._pack(v2_source, self.root / "v2.zip", rules=False)
        install_root = self.root / "installed"
        self._json(self._run("install", v1, "--root", install_root))
        result = self._run("install", v2, "--root", install_root)
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
