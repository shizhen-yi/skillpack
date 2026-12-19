"""Exercise the CLI with fictional source documents and archives."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from skillpack import bundle

ROOT = Path(__file__).resolve().parents[1]
HEADER = "---\nname: sample-guide\ndescription: A fictional manual.\nversion: 1.0.0\n---\n"
ERROR = "missing or unsafe local Markdown reference"


class LinkFeedbackTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.source = self.folder / "private source"
        self.source.mkdir()
        self.archive = self.folder / "example.zip"
        self.main = self.source / "SKILL.md"
        self.main.write_text(HEADER + "# Sample\n", encoding="utf8")
        self.extra = self.source / "drafts"
        self.extra.mkdir()
        (self.extra / "z.txt").write_bytes(b"Example")
        self.document = self.extra / "展览 说明.md"

    def cli(self, *args, code=2):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "skillpack", *map(str, args)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertFalse(result.stdout if code else result.stderr)
        return json.loads(result.stderr if code else result.stdout)

    def pack(self, *args, **kwargs):
        return self.cli("pack", self.source, "-o", self.archive, *args, **kwargs)

    def test_document_id_and_line_without_text_or_paths(self):
        self.document.write_text(
            "# Unreleased\n\n[private label](<missing name.md>)\n", encoding="utf8"
        )
        result = self.pack("--dry-run")
        self.assertEqual(set(result), {"error", "file_id", "line", "hint"})
        self.assertEqual(result["error"], ERROR)
        self.assertEqual((result["file_id"], result["line"]), ("f003", 3))
        self.assertIn("--show-file", result["hint"])
        for text in ("drafts", "说明", "private", "missing name", str(self.folder)):
            self.assertNotIn(text, json.dumps(result, ensure_ascii=False))
        self.assertFalse(self.archive.exists())

    def test_show_only_the_relative_source_file(self):
        self.document.write_bytes(b"[read][guide]\r\n\r\n[guide]:\t<hidden name.md> \"Title\"\r\n")
        self.assertEqual(
            self.pack("--show-file"),
            {"error": ERROR, "file_id": "f003", "line": 3, "file": "drafts/展览 说明.md"},
        )
        self.assertFalse(self.archive.exists())

    def test_multiline_inline_destination_and_inserted_version(self):
        body = '[read](\n <drafts/unlisted note.md> "Title")\n'
        self.main.write_text(HEADER.replace("version: 1.0.0\n", "") + body, encoding="utf8")
        before = self.main.read_bytes()
        result = self.pack("--version", "1.2.0", "--show-file")
        self.assertEqual(result["file"], "SKILL.md")
        # The prepared copy contains two inserted metadata lines.
        self.assertEqual(result["line"], 8)
        self.assertEqual(before, self.main.read_bytes())

    def test_document_ids_are_stable_for_zip_and_directory(self):
        self.document.write_text("line one\n![art](<missing icon.md>)\n", encoding="utf8")
        local = self.pack("--show-file")
        files = bundle.read_tree(self.source)
        manifest = {"name": "sample-guide", "version": "1.0.0"}
        self.archive.write_bytes(bundle.encode(manifest, files))
        self.assertEqual(self.cli("verify", self.archive, "--show-file"), local)
        hidden = self.cli("verify", self.archive)
        self.assertNotIn("file", hidden)
        self.assertEqual((hidden["file_id"], hidden["line"]), ("f003", 2))
        store = self.folder / "unused"
        self.assertEqual(
            self.cli("install", self.archive, "--root", store, "--show-file"), local
        )
        self.assertFalse(store.exists())

    def test_restoring_target_allows_pack_and_verify(self):
        self.main.write_text(
            HEADER
            + '[guide](<drafts/展览 说明.md> "English title")\n\n'
            + "[read][note]\n\n[note]: <drafts/展览 说明.md>\n",
            encoding="utf8",
        )
        self.assertEqual(self.pack()["line"], 6)
        self.document.write_text("[back](../SKILL.md#sample)\n", encoding="utf8")
        packed = self.pack("--show-file", code=0)
        checked = self.cli("verify", self.archive, code=0)
        self.assertEqual(packed["sha256"], checked["sha256"])
        self.assertNotIn("file", packed)
        self.assertNotIn("file", checked)

    def test_residual_scans_keep_their_previous_format(self):
        self.document.write_text("Contact fictional@example.org\n", encoding="utf8")
        blocked = self.pack("--show-file", code=1)
        self.assertEqual(set(blocked), {"error", "findings"})
        self.assertNotIn("fictional@", json.dumps(blocked))
        self.assertNotIn("drafts", json.dumps(blocked))

    def test_example_link_is_packaged_unchanged_and_zip_verifies(self):
        body = "```md\n[placeholder](not-a-file.md)\n```\n[actual](../SKILL.md)\n"
        self.document.write_text(body, encoding="utf8")
        packed = self.pack(code=0)
        self.assertEqual(packed["sha256"], self.cli("verify", self.archive, code=0)["sha256"])
        import zipfile
        with zipfile.ZipFile(self.archive) as archive:
            self.assertEqual(archive.read("drafts/展览 说明.md"), body.encode())

    def test_residual_scanner_still_sees_inside_fences(self):
        self.document.write_text("~~~\nfictional@example.org\n~~~\n", encoding="utf8")
        result = self.pack(code=1)
        self.assertTrue(result["findings"])
        self.assertNotIn("fictional@", json.dumps(result))
        self.assertFalse(self.archive.exists())
