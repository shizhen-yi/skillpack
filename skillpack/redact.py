"""Literal mappings and a non-disclosing residual scan for UTF-8 files."""

import csv
import io
import json
import re
from pathlib import PurePosixPath
from urllib.parse import unquote

from .checks import EXTS, load_json, require, table

_PATTERNS = {
    "email": r"\b[A-Z0-9._%+-]{1,128}@[A-Z0-9.-]{1,255}\.[A-Z]{2,}\b",
    "absolute_user_path": r"(?:/(?:Users|home)/[^/\s\"']+|[A-Z]:[\\/]Users[\\/][^\\/\s\"']+)",
    "private_key": r"-----BEGIN [^-\r\n]*PRIVATE KEY-----",
    "internal_endpoint": (
        r"\b(?:(?:10|127)\.\d{1,3}|192\.168|169\.254|172\.(?:1[6-9]|2\d|3[01]))"
        r"\.\d{1,3}\.\d{1,3}\b|(?:https?://)(?:localhost\b|\[::1\]|"
        r"[a-z0-9.-]+\.(?:internal|intranet|local|lan|corp)\b)"
    ),
    "internal_host": (
        r"\b[A-Za-z0-9][A-Za-z0-9.-]{0,252}\.(?:internal|intranet|local|lan|corp)\b"
        r"|\b(?:f[cd][0-9a-f]{2}|fe[89ab][0-9a-f]):[0-9a-f:]*:[0-9a-f:]+"
    ),
    "credential": (
        r"""\b(?:password|passwd|secret|client[_-]?secret|api[_-]?key|access[_-]?token|"""
        r"""refresh[_-]?token|authorization|token)\b["']?\s*[:=]\s*["']?[^\s,'"{}]+"""
        r"""|\bbearer\s+[A-Za-z0-9._~+/=-]{8,}|\b(?:gh[pousr]_|github_pat_|sk-)[A-Za-z0-9_-]{16,}"""
        r"""|\bhttps?://[^/\s@]+:[^/\s@]+@"""
    ),
}
PATTERNS = {k: re.compile(v, re.IGNORECASE) for k, v in _PATTERNS.items()}
PLACEHOLDER = re.compile(r"\{\{[^{}\r\n]+\}\}|\$\{[A-Za-z_]\w*\}|\$[A-Za-z_]\w*")
STRING = re.compile(r'"(?:[^"\\]|\\.)*"')


def _rules(rules):
    require(isinstance(rules, dict) and len(rules) <= 256, "invalid mapping")
    require(all(isinstance(k, str) for k in rules), "expected text mapping keys")
    for old, new in rules.items():
        require(
            all(
                isinstance(x, str) and x.strip() and x.isprintable() and len(x) <= 1024
                for x in (old, new)
            ),
            "expected short single-line strings",
        )
        require(not any(key in new for key in rules), "replacement contains a source token")
        require(not any(key != old and key in old for key in rules), "overlapping source tokens")
    return re.compile("|".join(map(re.escape, rules))) if rules else None


def _edit(text, pattern, rules):
    hits = 0
    size = len(text)

    def replace(match):
        nonlocal hits, size
        hits += 1
        new = rules[match.group()]
        size += len(new) - len(match.group())
        require(size <= 2 * 1024 * 1024, "expanded text too large")
        return new

    new = pattern.sub(replace, text)
    require(
        PLACEHOLDER.findall(text) == PLACEHOLDER.findall(new),
        "mapping would change a template placeholder",
    )
    return new, hits


def _json_edit(raw, pattern, rules):
    # Edit only valid JSON string tokens. Preserve numeric spelling and layout.
    load_json(raw)
    text = raw.decode()
    count = 0
    length = len(text)

    def edit_string(match):
        nonlocal count, length
        value = json.loads(match.group())
        out, n = _edit(value, pattern, rules)
        if not n:
            return match.group()
        require(not re.compile(r"\s*:").match(text, match.end()), "mapping would change a JSON key")
        count += n
        new = json.dumps(out, ensure_ascii=False)
        length += len(new) - len(match.group())
        require(length <= 2 * 1024 * 1024, "expanded JSON too large")
        return new

    return STRING.sub(edit_string, text), count


def _csv_edit(raw, pattern, rules):
    rows = table(raw)
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\r\n" if b"\r\n" in raw else "\n")
    count = 0
    for i, row in enumerate(rows):
        updated = []
        for cell in row:
            value, n = _edit(cell, pattern, rules)
            require(i or not n, "mapping would change a CSV header")
            if n:
                require(
                    not value.lstrip().startswith(("=", "@", "+", "-"))
                    or value.lstrip()[:1] == cell.lstrip()[:1],
                    "unsafe spreadsheet prefix",
                )
            updated.append(value)
            count += n
        writer.writerow(updated)
        require(out.tell() <= 2 * 1024 * 1024, "expanded CSV too large")
    return out.getvalue(), count


def transform(files, rules):
    """Keep the tree and input bytes intact. Only return the prepared copy."""
    pattern = _rules(rules)
    output, entries = {}, []
    total = size = 0
    require(
        isinstance(files, dict)
        and all(isinstance(p, str) and isinstance(b, bytes) for p, b in files.items()),
        "expected file bytes",
    )
    for i, (path, raw) in enumerate(files.items(), 1):
        suffix = PurePosixPath(path).suffix.lower()[1:]
        require(suffix in EXTS and isinstance(raw, bytes), "invalid file input")
        require(not any(k in path for k in rules), "mapping matched a filename")
        text, count = raw.decode(), 0
        if pattern:
            if suffix == "json":
                text, count = _json_edit(raw, pattern, rules)
            elif suffix == "csv":
                text, count = _csv_edit(raw, pattern, rules)
            else:
                new, count = _edit(text, pattern, rules)
                if count and suffix == "md":
                    require(
                        [s.count("|") for s in text.splitlines()]
                        == [s.count("|") for s in new.splitlines()],
                        "Markdown table structure changed",
                    )
                text = new
        require(not any(k in text for k in rules), "mapping left residual text")
        output[path] = text.encode() if count else raw
        size += len(output[path])
        require(size <= 8 * 1024 * 1024, "expanded tree too large")
        total += count
        entries.append({"file_id": "f%03d" % i, "replacements": count})
    return output, {"file_count": len(output), "replacement_count": total, "files": entries}


def scan(files, rules=None):
    """Report categories and stable ordinals. Never echo matches or paths."""
    if rules is not None:
        _rules(rules)
    findings = []
    require(
        isinstance(files, dict)
        and all(isinstance(p, str) and isinstance(b, bytes) for p, b in files.items()),
        "expected file bytes",
    )
    for i, (path, raw) in enumerate(files.items(), 1):
        text = raw.decode()
        variants = [path + "\n" + text]
        if path.lower().endswith(".json"):
            load_json(raw)
            variants.append("\n".join(json.loads(m.group()) for m in STRING.finditer(text)))
            variants.append(json.dumps(load_json(raw), ensure_ascii=False))
        elif path.lower().endswith(".csv"):
            variants.append("\n".join(v for row in table(raw) for v in row))
        if "%" in text:
            variants.append(unquote(text))
        counts = {
            kind: max(sum(1 for _ in pattern.finditer(v)) for v in variants)
            for kind, pattern in PATTERNS.items()
        }
        if rules:
            folded = [s.casefold() for s in variants]
            counts["mapping"] = max(sum(s.count(k.casefold()) for k in rules) for s in folded)
        for kind, count in counts.items():
            if count:
                findings.append({"file_id": "f%03d" % i, "category": kind, "count": count})
    return findings
