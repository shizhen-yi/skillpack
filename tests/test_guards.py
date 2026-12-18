"""Negative cases for structural and release checks, using only invented records."""

import io
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from skillpack import bundle, store
from skillpack.checks import identity, swap_samples
from skillpack.redact import scan, transform

FIXTURES = Path(__file__).resolve().parents[1] / "examples"
RULES = json.loads((FIXTURES / "rules.json").read_text(encoding="utf8"))


def release(which):
    return bundle.build(FIXTURES / which, RULES, FIXTURES / "samples")


class GuardTests(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.home = Path(box.name)
        self.origin = self.home / "src"
        shutil.copytree(FIXTURES / "v1", self.origin)

    def install(self):
        for which in ["v1", "v2"]:
            m, f = bundle.unpack(release(which)[0])
            store.deploy(self.home, m, f, upgrade=which == "v2")
        return self.home / "gallery-label"

    def test_retained_snapshot_and_state_drift(self):
        base = self.install()
        store.rollback(self.home, "gallery-label")
        p = base / "versions/1.1.0/SKILL.md"
        p.write_bytes(p.read_bytes() + b"Edited")
        with self.assertRaises(ValueError):
            store.status(self.home, "gallery-label")

    def test_bad_backup_stops_rollback(self):
        base = self.install()
        state = (base / "state.json").read_bytes()
        (base / "versions/1.0.0/data/list.csv").unlink()
        with self.assertRaises(ValueError):
            store.rollback(self.home, "gallery-label")
        self.assertEqual(state, (base / "state.json").read_bytes())

    def test_lock_and_failed_rollback_keep_the_active_version(self):
        base = self.install()
        (base / ".lock").mkdir()
        with self.assertRaises(ValueError):
            store.rollback(self.home, "gallery-label")
        (base / ".lock").rmdir()
        with patch("skillpack.store._save", side_effect=OSError("write failed")):
            with self.assertRaises(ValueError):
                store.rollback(self.home, "gallery-label")
        self.assertEqual(store.status(self.home, "gallery-label")["version"], "1.1.0")

    def test_upgrade_requires_install_and_no_overwrite(self):
        m, files = bundle.unpack(release("v1")[0])
        for dry in (False, True):
            with self.assertRaises(ValueError):
                store.deploy(self.home, m, files, upgrade=True, dry_run=dry)
        (self.home / "gallery-label").mkdir()
        (self.home / "gallery-label" / "notes").write_bytes(b"keep")
        with self.assertRaises(ValueError):
            store.deploy(self.home, m, files)
        self.assertEqual((self.home / "gallery-label" / "notes").read_bytes(), b"keep")

    def test_deterministic_round_trip_and_no_source_edits(self):
        original = bundle.read_tree(self.origin)
        raw, m, report = bundle.build(self.origin, RULES, FIXTURES / "samples")
        self.assertEqual(raw, release("v1")[0])
        self.assertEqual(report["sample_files"], 2)
        self.assertEqual(bundle.read_tree(self.origin), original)
        for old in [*RULES, "River Lantern", "Mina Okada", "Quiet Orbit"]:
            self.assertNotIn(old.encode(), raw)
        self.assertIn(b"Sample Vessel", raw)
        self.assertEqual(bundle.unpack(raw, RULES)[0], m)
        path = self.home / "release.zip"
        bundle.publish(path, raw)
        with self.assertRaises(ValueError):
            bundle.publish(path, b"other")
        self.assertEqual(path.read_bytes(), raw)

    def test_unsupported_source_files(self):
        for path, data in [(".env", b"hidden"), ("notes.bin", b"x"), ("bad.txt", b"\x00")]:
            f = self.origin / path
            f.write_bytes(data)
            with self.assertRaises(ValueError):
                bundle.build(self.origin, RULES)
            f.unlink()
        (self.origin / "another.md").symlink_to(self.origin / "SKILL.md")
        with self.assertRaises(ValueError):
            bundle.build(self.origin, RULES)

    def test_reject_changed_archive_shape(self):
        raw = release("v1")[0]
        with self.assertRaises(ValueError):
            bundle.unpack(raw + b"trailing content")
        with self.assertRaises(ValueError):
            bundle.unpack(raw[:-15])
        for path in ["../other.txt", "/outside.txt", "a\\b.txt", ".env"]:
            fake = io.BytesIO()
            with zipfile.ZipFile(fake, "w") as z:
                z.writestr(path, b"x")
            with self.assertRaises(ValueError):
                bundle.unpack(fake.getvalue())

    def test_reject_broken_reference_and_mismatched_probe(self):
        guide = self.origin / "references/legacy.md"
        guide.rename(guide.with_name("different.md"))
        with self.assertRaisesRegex(ValueError, "reference"):
            bundle.build(self.origin, RULES)
        guide.write_bytes(b"# Guide")
        p = self.origin / "probe.json"
        p.write_bytes(p.read_bytes().replace(b"1.0.0", b"1.0.1"))
        with self.assertRaisesRegex(ValueError, "probe identity"):
            bundle.build(self.origin, RULES)

    def test_tables_and_placeholders(self):
        for path, data, mapping in [
            ("label.md", b"| x |", {" x ": "a|b"}),
            ("rows.csv", b"key,value\na,b", {"key": "new"}),
            ("label.txt", b"$title", {"title": "name"}),
            ("card.md", b"{{ title }}", {"title": "item"}),
            ("rows.csv", b"key,value\na,b", {"b": "=1+1"}),
        ]:
            with self.assertRaises(ValueError):
                transform({path: data}, mapping)

    def test_escaped_data_and_numeric_precision(self):
        raw = b'{"value":0.1234567890123456789012,"name":"F\\u006fo"}'
        out, _ = transform({"x.json": raw}, {"Foo": "Bar"})
        self.assertIn(b"0.1234567890123456789012", out["x.json"])
        self.assertIn(b"Bar", out["x.json"])
        self.assertTrue(scan({"x.json": b'{"password":"sample"}'}))
        self.assertTrue(scan({"test@fiction.invalid.txt": b"fiction"}))
        self.assertTrue(scan({"x.json": b'{"a":"hello\\u0040fake.invalid"}'}))
        self.assertTrue(scan({"foo.txt": b"KT%2D928"}, RULES))
        self.assertTrue(scan({"foo.txt": b"fieldstone labs"}, RULES))

    def test_internal_hosts_and_invalid_mapping(self):
        for item in (b"db.internal:1234", b"https://[fd12::41]/notes", b"[fe80::a]"):
            self.assertTrue(scan({"doc.txt": item}))
        with self.assertRaises(ValueError):
            scan({"doc.md": "invalid"})
        with self.assertRaises(ValueError):
            transform({"doc.md": b"data"}, {"a": "b", 2: 3})

    def test_reject_wrong_sample_shape(self):
        for path, original, new in [
            ("items.csv", b"a,b\nx,y", b"a,z\nx,y"),
            ("items.csv", b"a,b\nx,y", b"a,b\nx,y\nm,n"),
            ("data.json", b'{"v":2}', b'{"v":"2"}'),
            ("data.json", b'{"a":true}', b'{"b":true}'),
        ]:
            with self.assertRaises(ValueError):
                swap_samples({path: original}, {path: new})

    def test_unversioned_copy_and_ambiguous_fields(self):
        original = b"---\nname: test-skill\ndescription: Write notes.\n---\nRead the input."
        name, version, copy = identity(original, "2.0.0")
        self.assertEqual((name, version), identity(copy)[:2])
        with self.assertRaises(ValueError):
            identity(copy, "1.0.0")
        with self.assertRaises(ValueError):
            identity(copy.replace(b"name:", b"name: one\nname:"))
        self.assertNotIn(b"version", original)
