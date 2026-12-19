"""Small, explicit package profile. No evaluation of YAML tags or skill code."""

import csv
import io
import json
import math
import posixpath
import re
import unicodedata
from pathlib import PurePosixPath
from string import Template
from urllib.parse import unquote

EXTS = set(
    [
        "md",
        "txt",
        "csv",
        "json",
        "yaml",
        "yml",
        "py",
        "sh",
        "js",
        "ts",
        "html",
        "css",
        "toml",
        "ini",
    ]
)
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
VERSION = re.compile(r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}")
RESERVED = re.compile(r"(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?", re.IGNORECASE)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def load_json(data):
    def unique(pairs):
        require(len(dict(pairs)) == len(pairs), "duplicate JSON key")
        return dict(pairs)

    def finite(x):
        number = float(x)
        require(math.isfinite(number), "non-finite JSON number")
        return number

    try:
        obj = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=unique,
            parse_constant=finite,
            parse_float=finite,
        )
        json.dumps(obj, ensure_ascii=False).encode("utf-8")
        return obj
    except (UnicodeError, ValueError, RecursionError, OverflowError):
        raise ValueError("invalid or ambiguous JSON") from None


def safe_path(path):
    require(isinstance(path, str) and 0 < len(path.encode()) <= 220, "invalid path length")
    require(
        not re.search(r'[:*?"<>|\\]', path)
        and not any(unicodedata.category(c).startswith("C") for c in path),
        "unsafe path",
    )
    parts = path.split("/")
    require(
        len(parts) <= 16
        and all(
            part
            and not part.startswith(".")
            and part.strip() == part
            and not part.endswith(".")
            and not RESERVED.fullmatch(part)
            for part in parts
        ),
        "hidden, reserved or unsafe path",
    )


def check_paths(names):
    prefixes = {}
    for path in names:
        safe_path(path)
        parts = path.split("/")
        for n in range(1, len(parts) + 1):
            prefix = "/".join(parts[:n])
            norm = unicodedata.normalize("NFC", prefix).casefold()
            value = (prefix, n == len(parts))
            require(prefixes.setdefault(norm, value) == value, "ambiguous file or folder")
        require(path.casefold() != "manifest.json", "manifest.json is reserved")
        require(PurePosixPath(path).suffix.lower()[1:] in EXTS, "unsupported file type")


def scalar(raw):
    raw = raw.strip()
    require(raw and not re.search(r"[\x00-\x1f\x7f]", raw), "invalid front matter value")
    if raw[0] == '"':
        value = load_json(raw.encode())
        require(
            isinstance(value, str) and value.strip() and value.isprintable(), "invalid quoted field"
        )
        return value
    if raw[0] == "'":
        require(
            len(raw) > 2 and raw[-1] == "'" and "'" not in raw[1:-1].replace("''", ""),
            "invalid single-quoted field",
        )
        return raw[1:-1].replace("''", "'")
    require(
        raw[0] not in "#&*!|>{}[]%@`"
        and ": " not in raw
        and " #" not in raw
        and not raw.endswith(":")
        and not raw.startswith(("- ", "? ")),
        "use simple values or quote the front matter field",
    )
    require(
        raw.lower() not in {"yes", "no", "null", "true", "false", "on", "off", "~"},
        "quote YAML scalar",
    )
    return raw


def identity(data, fallback=None):
    """Read the supported YAML subset. Return the header identity and canonical input."""
    text = data.decode("utf-8").replace("\r\n", "\n")
    lines = text.split("\n")
    require(lines[0] == "---" and "---" in lines[1:], "missing SKILL.md front matter")
    end = lines.index("---", 1)
    fields, meta = {}, {}
    active = False
    pos = None
    for i, line in enumerate(lines[1:end], 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r"(  )?([A-Za-z0-9_-]+):(?: (.*))?", line)
        require(match, "use single-line front matter fields")
        indent, key, raw = match.groups()
        if not indent:
            active = key == "metadata"
            if active:
                require(not raw and pos is None, "expected one metadata mapping")
                pos = i
                continue
            require(
                key
                in {"name", "description", "version", "license", "allowed-tools", "compatibility"},
                "unsupported top-level field",
            )
        else:
            require(active, "misplaced metadata field")
        target = meta if indent else fields
        require(key not in target, "duplicate front matter key")
        target[key] = scalar(raw or "")
    name, description = fields.get("name", ""), fields.get("description", "")
    require(
        len(name) <= 64
        and NAME.fullmatch(name)
        and not RESERVED.fullmatch(name)
        and name not in {"true", "false", "null", "yes", "no", "on", "off"}
        and not name.isdigit(),
        "invalid skill name",
    )
    require(
        description.strip()
        and len(description) <= 1024
        and not re.search("[<>]", description)
        and not description.startswith("[TODO:"),
        "missing or invalid description",
    )
    require(any(line.strip() for line in lines[end + 1 :]), "empty skill body")
    require("version" not in meta or "version" not in fields, "multiple version declarations")
    version = meta.get("version") or fields.get("version") or fallback
    require(isinstance(version, str) and VERSION.fullmatch(version), "expected version X.Y.Z")
    if fallback is not None:
        require(version == fallback, "version differs from --version")
        if "version" not in meta and "version" not in fields:
            insert = ['  version: "' + version + '"']
            if pos is None:
                insert.insert(0, "metadata:")
            at = end if pos is None else pos + 1
            lines[at:at] = insert
            data = "\n".join(lines).encode("utf8")
    return name, version, data


def table(data):
    try:
        rows = list(csv.reader(io.StringIO(data.decode("utf8"), newline=""), strict=True))
    except csv.Error:
        raise ValueError("malformed CSV") from None
    require(
        rows
        and rows[0]
        and all(s.strip() for s in rows[0])
        and len(set(rows[0])) == len(rows[0])
        and all(len(row) == len(rows[0]) for row in rows),
        "inconsistent CSV columns",
    )
    return rows


def shape(obj):
    if isinstance(obj, dict):
        return {k: shape(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [shape(v) for v in obj]
    return type(obj).__name__


def swap_samples(files, samples):
    result = dict(files)
    for path, replacement in samples.items():
        require(
            path in files and path.lower().endswith((".json", ".csv")) and path != "probe.json",
            "sample must replace an existing CSV or JSON dataset",
        )
        original = files[path]
        if path.lower().endswith(".csv"):
            old, new = table(original), table(replacement)
            require(old[0] == new[0] and len(old) == len(new), "sample column or row mismatch")
        else:
            require(
                shape(load_json(original)) == shape(load_json(replacement)),
                "sample keys, counts or value types differ",
            )
        require(original != replacement, "sample replacement unchanged")
        result[path] = replacement
    return result


class MarkdownReferenceError(ValueError):
    """A position in the prepared file, without the link text or its target."""

    def __init__(self, path, files, line):
        super().__init__("missing or unsafe local Markdown reference")
        self.path = path
        self.file_id = "f%03d" % (sorted(files).index(path) + 1)
        self.line = line


FENCE_OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
FENCE_CLOSE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$")


def _mask_closed_fences(text):
    """Skip example links only in closed, top-level Markdown code fences.

    Preserve line numbers. Leave an unclosed block visible to link checks.
    This view is local to links(). Other checks still see all original text.
    """
    lines = text.split("\n")
    marker = None
    for i, line in enumerate(lines):
        if marker is None:
            opening = FENCE_OPEN.fullmatch(line)
            if not opening:
                continue
            token, info = opening.groups()
            if token[0] == "`" and "`" in info:
                continue
            marker, start = token, i
        else:
            closing = FENCE_CLOSE.fullmatch(line)
            if closing and closing[1].startswith(marker):
                for j in range(start, i + 1):
                    lines[j] = ""
                marker = None
    return "\n".join(lines)


def links(path, data, files):
    """Check simple relative inline Markdown links and reference definitions."""
    text = data.decode().replace("\r\n", "\n").replace("\r", "\n")
    text = _mask_closed_fences(text)
    patterns = (
        r"\]\(\s*(<[^>\n]+>|[^\s)]+)",
        r"(?m)^ {0,3}\[[^\]]+\]:[ \t]*(<[^>\n]+>|\S+)",
    )
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            ref = match.group(1)
            target = unquote(ref.strip("<>").split("#", 1)[0].split("?", 1)[0])
            if not target or re.match(r"^https?://", target, re.IGNORECASE):
                continue
            dest = posixpath.normpath(posixpath.join(posixpath.dirname(path), target))
            if dest not in files:
                line = 1 + text.count("\n", 0, match.start(1))
                raise MarkdownReferenceError(path, files, line)


def probe(files, name, version):
    """Load and render one declarative sample. No plugin code or shell involved."""
    require("probe.json" in files, "skill has no probe.json")
    spec = load_json(files["probe.json"])
    require(
        isinstance(spec, dict)
        and set(spec) == {"name", "version", "template", "input"}
        and (spec["name"], spec["version"]) == (name, version),
        "probe identity differs from SKILL.md",
    )
    src, template = spec["input"], spec["template"]
    require(
        all(isinstance(p, str) and p in files for p in (src, template))
        and src.endswith(".json")
        and template.endswith(".txt"),
        "probe needs a bundled JSON input and text template",
    )
    values = load_json(files[src])
    require(
        isinstance(values, dict) and all(isinstance(x, (str, int, float)) for x in values.values()),
        "probe expects scalar fields",
    )
    try:
        layout = files[template].decode()
        require(len(layout) <= 4096, "probe template too long")
        length = 0
        for token in Template.pattern.finditer(layout):
            key = token.group("named") or token.group("braced")
            if key:
                length += len(str(values[key]))
                require(length <= 4096, "probe expansion too long")
        rendered = Template(layout).substitute(values).strip()
    except (KeyError, ValueError):
        raise ValueError("probe template mismatch") from None
    require(0 < len(rendered) <= 4096, "empty or oversized probe output")
    return rendered
