"""Bounded, deterministic Skillpack archives with read-back verification."""

import hashlib
import io
import json
import os
import stat
import tempfile
import zipfile
from pathlib import Path

from .checks import (
    check_paths,
    identity,
    links,
    load_json,
    probe,
    require,
    safe_path,
    swap_samples,
    table,
)
from .redact import scan, transform

MAX_FILES = 256
MAX_FILE = 2 * 1024 * 1024
MAX_TREE = 8 * 1024 * 1024
MAX_ZIP = MAX_TREE + 512 * 1024


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_file(path, limit=MAX_FILE):
    path = Path(path)
    require(
        not path.is_symlink() and path.is_file() and path.stat().st_size <= limit,
        "expected a regular file within size limit",
    )
    with path.open("rb") as f:
        data = f.read(limit + 1)
    require(len(data) <= limit, "file exceeds limit")
    return data


def read_tree(path, *, snapshot=False):
    root = Path(path)
    require(not root.is_symlink() and root.is_dir(), "expected a directory without links")
    files = {}
    total = 0
    dirs = [root]
    visited = 0
    while dirs:
        directory = dirs.pop()
        for item in directory.iterdir():
            visited += 1
            require(visited <= 1024, "too many entries")
            rel = item.relative_to(root).as_posix()
            require(not item.is_symlink(), "links are not supported")
            if snapshot and rel == "manifest.json":
                require(item.is_file(), "invalid manifest")
                continue
            safe_path(rel)
            if item.is_dir():
                require(any(item.iterdir()), "empty directory cannot be represented")
                dirs.append(item)
                continue
            require(len(files) < MAX_FILES, "too many files")
            raw = read_file(item)
            total += len(raw)
            require(total <= MAX_TREE, "input exceeds size limit")
            files[rel] = raw
    check_paths(files)
    return dict(sorted(files.items()))


def content(files):
    require(
        0 < len(files) <= MAX_FILES and sum(map(len, files.values())) <= MAX_TREE,
        "empty or oversized file set",
    )
    check_paths(files)
    for path, raw in files.items():
        require(len(raw) <= MAX_FILE and b"\0" not in raw, "oversized or binary input")
        raw.decode("utf8")
        if path.lower().endswith(".json"):
            load_json(raw)
        if path.lower().endswith(".csv"):
            table(raw)


class Blocked(ValueError):
    def __init__(self, findings):
        super().__init__("residual scan blocked release")
        self.findings = findings


def clean(files, rules=None):
    findings = scan(files, rules)
    if findings:
        raise Blocked(findings)


def validate(files, name, version):
    content(files)
    require("SKILL.md" in files, "missing SKILL.md")
    actual_name, actual_version, _ = identity(files["SKILL.md"])
    require((actual_name, actual_version) == (name, version), "skill identity mismatch")
    for path, data in files.items():
        if path.lower().endswith(".md"):
            links(path, data, files)
    if "probe.json" in files:
        rendered = probe(files, name, version)
        clean({"output.txt": rendered.encode()})
    clean(files)
    return {
        "format": 1,
        "name": name,
        "version": version,
        "files": {p: sha(v) for p, v in sorted(files.items())},
    }


def encode(manifest, files):
    buffer = io.BytesIO()
    data = json.dumps(manifest, sort_keys=True, ensure_ascii=False, indent=2).encode() + b"\n"
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for path, raw in sorted({**files, "manifest.json": data}.items()):
            info = zipfile.ZipInfo(path, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(info, raw)
    return buffer.getvalue()


def unpack(raw, rules=None):
    """Only accept the canonical, uncompressed profile produced by pack."""
    require(len(raw) <= MAX_ZIP, "archive exceeds size limit")
    files = {}
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            require(len(z.infolist()) <= MAX_FILES + 1, "too many archive entries")
            for entry in z.infolist():
                path = entry.filename
                safe_path(path)
                require(
                    entry.orig_filename == path
                    and path not in files
                    and entry.file_size <= MAX_FILE
                    and entry.compress_size == entry.file_size
                    and entry.compress_type == zipfile.ZIP_STORED
                    and not entry.flag_bits & 1
                    and stat.S_ISREG(entry.external_attr >> 16),
                    "invalid archive member",
                )
                files[path] = z.read(entry)
    except (zipfile.BadZipFile, EOFError, RuntimeError, NotImplementedError, OverflowError):
        raise ValueError("unreadable archive") from None
    require("manifest.json" in files, "missing manifest")
    manifest = load_json(files.pop("manifest.json"))
    require(isinstance(manifest, dict), "invalid manifest")
    expected = validate(files, manifest.get("name"), manifest.get("version"))
    require(
        expected == manifest and encode(expected, files) == raw,
        "archive does not match canonical manifest and contents",
    )
    if rules is not None:
        clean(files, rules)
        if "probe.json" in files:
            clean(
                {"output.txt": probe(files, expected["name"], expected["version"]).encode()}, rules
            )
    return expected, files


def build(source, rules=None, samples=None, version=None):
    files = read_tree(source)
    content(files)
    require("SKILL.md" in files, "missing SKILL.md")
    name, declared, files["SKILL.md"] = identity(files["SKILL.md"], version)
    replacements = read_tree(samples) if samples is not None else {}
    if samples is not None:
        require(replacements, "empty sample directory")
        content(replacements)
    files = swap_samples(files, replacements)
    before = scan(files, rules)
    files, report = transform(files, rules or {})
    clean(files, rules)
    manifest = validate(files, name, declared)
    data = encode(manifest, files)
    require(unpack(data, rules) == (manifest, files), "archive read-back mismatch")
    report.update(
        sample_files=len(replacements),
        categories_before_mapping=sorted({row["category"] for row in before}),
        residuals=0,
    )
    return data, manifest, report


def publish(path, raw):
    """Publish a complete, verified file without clobbering existing output."""
    path = Path(path)
    require(not path.is_symlink() and not path.exists(), "output already exists")
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=".skillpack-")
    try:
        with os.fdopen(handle, "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        require(read_file(temp, MAX_ZIP) == raw, "written file mismatch")
        os.link(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)
