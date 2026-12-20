"""Command-line entry point. Emit a JSON receipt for each completed operation."""

import argparse
import json
import sys
from pathlib import Path

from . import __version__, bundle, store
from .checks import MarkdownReferenceError, load_json, probe, require
from .redact import scan


def parser():
    p = argparse.ArgumentParser(
        prog="skillpack", description="Prepare and switch local skill releases."
    )
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(required=True, dest="op")
    actions = {
        "scan": "report residual categories without exposing values",
        "pack": "prepare and verify a deterministic ZIP",
        "verify": "check archive contents and identity",
        "install": "create a new local installation",
        "upgrade": "switch to a newer snapshot",
        "status": "read and verify the active snapshot",
        "probe": "render a local sample from the active version",
        "rollback": "restore the previous verified snapshot",
    }
    for op, doc in actions.items():
        q = sub.add_parser(op, help=doc, description=doc)
        if op in ("pack", "scan"):
            q.add_argument("source", type=Path)
        elif op in ("verify", "install", "upgrade"):
            q.add_argument("archive", type=Path)
            q.add_argument("--sha256", help="require this trusted archive fingerprint")
            q.add_argument("--expect-name", help="require this Skill name")
        else:
            q.add_argument("name")
        if op == "pack":
            q.add_argument("-o", "--output", type=Path, required=True)
            q.add_argument("--samples", type=Path, help="external directory of replacement data")
            q.add_argument("--version", help="supply a missing version or require an exact match")
        if op in ("scan", "pack", "verify", "install", "upgrade"):
            q.add_argument("--rules", type=Path, help="external literal replacement map")
        if op in ("install", "upgrade", "status", "probe", "rollback"):
            q.add_argument("--root", required=True, type=Path, help="dedicated local store")
        if op in ("pack", "install", "upgrade", "rollback"):
            q.add_argument("--dry-run", action="store_true", help="validate without writing")
        if op in ("upgrade", "rollback"):
            q.add_argument(
                "--changes",
                choices=("counts", "files"),
                help="with --dry-run, count changes or also list relative filenames locally",
            )
        if op != "scan":
            q.add_argument(
                "--show-file",
                action="store_true",
                help="on a broken Markdown link, include the relative source filename locally",
            )
        if op == "status":
            q.add_argument(
                "--show-path", action="store_true", help="include absolute path for local use"
            )
        if op in ("verify", "probe", "status"):
            q.add_argument("--expect", help="require this version")
    return p


def outside(root, path):
    require(
        not path.resolve().is_relative_to(root.resolve()),
        "keep output, rules and samples outside source",
    )


def run(a):
    op = a.op
    rules = None
    if getattr(a, "rules", None):
        rules = load_json(bundle.read_file(a.rules, 65536))
        require(
            isinstance(rules, dict) and 0 < len(rules) <= 256, "expected 1 to 256 external rules"
        )
    if op in ("scan", "pack"):
        if a.rules:
            outside(a.source, a.rules)
        if op == "scan":
            files = bundle.read_tree(a.source)
            bundle.content(files)
            issues = scan(files, rules)
            if issues:
                raise bundle.Blocked(issues)
            return {"file_count": len(files), "residuals": 0}
        outside(a.source, a.output)
        require(
            a.output.suffix.lower() == ".zip" and a.output.parent.is_dir(),
            "use a ZIP file in an existing directory",
        )
        require(not a.output.exists() and not a.output.is_symlink(), "output already exists")
        if a.samples:
            outside(a.source, a.samples)
            outside(a.samples, a.source)
            outside(a.samples, a.output)
            if a.rules:
                outside(a.samples, a.rules)
        raw, m, report = bundle.build(a.source, rules, a.samples, a.version)
        if not a.dry_run:
            bundle.publish(a.output, raw)
        return dict(
            report, name=m["name"], version=m["version"], sha256=bundle.sha(raw), dry_run=a.dry_run
        )
    if op in ("verify", "install", "upgrade"):
        raw = bundle.read_file(a.archive, bundle.MAX_ZIP)
        fingerprint = bundle.sha(raw)
        require(a.sha256 is None or a.sha256 == fingerprint, "unexpected archive fingerprint")
        m, files = bundle.unpack(raw, rules)
        require(a.expect_name is None or a.expect_name == m["name"], "unexpected skill name")
        if op == "verify":
            require(a.expect is None or a.expect == m["version"], "unexpected version")
            return {
                "name": m["name"],
                "version": m["version"],
                "sha256": fingerprint,
                "file_count": len(files),
                "residuals": 0,
            }
        result = store.deploy(
            a.root,
            m,
            files,
            upgrade=op == "upgrade",
            dry_run=a.dry_run,
            changes=getattr(a, "changes", None),
        )
        return dict(result, sha256=fingerprint, dry_run=a.dry_run)
    if op == "rollback":
        return store.rollback(a.root, a.name, dry_run=a.dry_run, changes=a.changes)
    result = store.status(a.root, a.name)
    require(a.expect is None or a.expect == result["version"], "unexpected active version")
    if op == "probe":
        files = bundle.read_tree(Path(result["path"]), snapshot=True)
        m = bundle.validate(files, a.name, result["version"])
        require(
            m == load_json(bundle.read_file(Path(result["path"]) / "manifest.json")),
            "changed snapshot",
        )
        output = probe(files, a.name, result["version"])
        require(store.status(a.root, a.name) == result, "version changed during probe")
        return {"name": a.name, "version": result["version"], "output": output}
    return result


def main():
    args = parser().parse_args()
    try:
        receipt = run(args)
        if "path" in receipt and not getattr(args, "show_path", False):
            receipt["relative_path"] = (
                Path(receipt.pop("path")).relative_to(args.root.resolve()).as_posix()
            )
    except bundle.Blocked as exc:
        print(json.dumps({"error": str(exc), "findings": exc.findings}), file=sys.stderr)
        return 1
    except (UnicodeError, OSError, RecursionError, OverflowError):
        print(
            json.dumps({"error": "invalid encoding, filesystem or resource limit"}), file=sys.stderr
        )
        return 2
    except MarkdownReferenceError as exc:
        detail = {"error": str(exc), "file_id": exc.file_id, "line": exc.line}
        if args.show_file:
            detail["file"] = exc.path
        else:
            detail["hint"] = "Use --show-file locally to see the relative filename."
        print(json.dumps(detail, ensure_ascii=False), file=sys.stderr)
        return 2
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(receipt, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
