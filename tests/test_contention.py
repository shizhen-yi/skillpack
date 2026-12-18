"""Concurrency and archive-boundary acceptance tests for skillpack."""

import io
import json
import multiprocessing
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

APP = Path(__file__).resolve().parents[1]


def _upgrade_worker(app, archive, root, start, result_queue):
    start.wait()
    result = subprocess.run(
        [sys.executable, "-m", "skillpack", "upgrade", str(archive), "--root", str(root)],
        cwd=str(app),
        text=True,
        capture_output=True,
        check=False,
    )
    result_queue.put((result.returncode, result.stdout, result.stderr))


class ContentionAcceptance(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "skillpack", *map(str, args)],
            cwd=str(APP),
            text=True,
            capture_output=True,
            check=False,
        )

    def write_skill(self, path, version):
        (path / "references").mkdir(parents=True)
        (path / "data").mkdir()
        (path / "SKILL.md").write_text(
            "---\nname: contention-skill\ndescription: Synthetic contention fixture.\n"
            'metadata:\n  version: "{}"\n---\n\n'
            "# Synthetic Skill\n\nAll records in this fixture are fictional.\n".format(version),
            encoding="utf-8",
        )
        (path / "references" / "guide.md").write_text(
            "# Guide\nSynthetic reference.\n", encoding="utf-8"
        )
        (path / "data" / "item.json").write_text(
            json.dumps({"title": "Synthetic", "year": 2001}), encoding="utf-8"
        )
        (path / "data" / "list.csv").write_text("title,year\nSynthetic,2001\n", encoding="utf-8")

    def write_samples(self, path):
        (path / "data").mkdir(parents=True)
        (path / "data" / "item.json").write_text(
            json.dumps({"title": "Sample", "year": 2000}), encoding="utf-8"
        )
        (path / "data" / "list.csv").write_text("title,year\nSample,2000\n", encoding="utf-8")

    def pack(self, source, samples, output):
        result = self.run_cli("pack", source, "--samples", samples, "-o", output)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_two_processes_contend_for_one_upgrade(self):
        with tempfile.TemporaryDirectory(prefix="skillpack-contention-") as temp:
            base = Path(temp)
            source1, source2, samples = base / "v1", base / "v2", base / "samples"
            self.write_skill(source1, "1.0.0")
            self.write_skill(source2, "2.0.0")
            self.write_samples(samples)
            v1, v2, root = base / "v1.zip", base / "v2.zip", base / "store"
            self.pack(source1, samples, v1)
            self.pack(source2, samples, v2)
            installed = self.run_cli("install", v1, "--root", root)
            self.assertEqual(installed.returncode, 0, installed.stderr)

            context = multiprocessing.get_context("spawn")
            start = context.Event()
            queue = context.Queue()
            processes = [
                context.Process(target=_upgrade_worker, args=(APP, v2, root, start, queue))
                for _ in range(2)
            ]
            for process in processes:
                process.start()
            start.set()
            results = [queue.get(timeout=30) for _ in processes]
            for process in processes:
                process.join(timeout=30)
                self.assertFalse(process.is_alive())
            self.assertEqual(sum(code == 0 for code, _, _ in results), 1, results)

            status = self.run_cli("status", "contention-skill", "--root", root)
            self.assertEqual(status.returncode, 0, status.stderr)
            payload = json.loads(status.stdout)
            self.assertEqual(payload["version"], "2.0.0")
            rollback = self.run_cli("rollback", "contention-skill", "--root", root)
            self.assertEqual(rollback.returncode, 0, rollback.stderr)
            restored = self.run_cli("status", "contention-skill", "--root", root)
            self.assertEqual(restored.returncode, 0, restored.stderr)
            self.assertEqual(json.loads(restored.stdout)["version"], "1.0.0")

    def verify_in_memory_archive(self, archive_bytes):
        with tempfile.TemporaryDirectory(prefix="skillpack-archive-") as temp:
            archive = Path(temp) / "bad.zip"
            archive.write_bytes(archive_bytes)
            result = self.run_cli("verify", archive)
            self.assertNotEqual(result.returncode, 0, result.stdout)

    def test_zip_symlink_member_is_rejected(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            link = zipfile.ZipInfo("SKILL.md")
            link.create_system = 3
            link.external_attr = (0o120777 << 16) | 0xA000
            archive.writestr(link, "../outside")
        self.verify_in_memory_archive(stream.getvalue())

    def test_zip_duplicate_path_member_is_rejected(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr("SKILL.md", "first")
            archive.writestr("SKILL.md", "second")
        self.verify_in_memory_archive(stream.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
