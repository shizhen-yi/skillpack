"""Build a portable CLI, exercise it in a temporary store, and emit a release kit."""

import argparse
import base64
import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = "gallery-label"


def check(test, label):
    if not test:
        raise RuntimeError(label)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_zip(path, files):
    with zipfile.ZipFile(path, "x", zipfile.ZIP_STORED) as archive:
        for rel, data in sorted(files.items()):
            item = zipfile.ZipInfo(rel, (1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, data)


def process(cli, work, *args, expected=0):
    r = subprocess.run(
        [sys.executable, "-I", str(cli), *map(str, args)],
        cwd=work,
        text=True,
        capture_output=True,
        check=False,
        encoding="utf8",
    )
    check(r.returncode == expected, r.stderr or "unexpected exit code")
    return json.loads(r.stderr if expected else r.stdout)


def demo(dest):
    cli = dest / "skillpack.pyz"
    modules = {f"skillpack/{p.name}": p.read_bytes() for p in (ROOT / "skillpack").glob("*.py")}
    modules["__main__.py"] = b"from skillpack.__main__ import main\nraise SystemExit(main())\n"
    write_zip(cli, modules)
    kit = {"skillpack.pyz": cli.read_bytes(), "START.md": (ROOT / "docs/START.md").read_bytes()}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)

        def call(*args, **kw):
            return process(cli, work, *args, **kw)

        examples = ROOT / "examples"
        rules = examples / "rules.json"
        report = {"packages": [], "steps": [], "skills": []}
        for skill in ("skillpack-prepare", "skillpack-release"):
            archive = dest / (skill + ".zip")
            result = call("pack", ROOT / "skills" / skill, "-o", archive)
            call("verify", archive, "--sha256", result["sha256"], "--expect-name", skill)
            report["skills"].append({"name": skill, "sha256": result["sha256"]})
            with zipfile.ZipFile(archive) as z:
                for path in z.namelist():
                    if path != "manifest.json":
                        kit[f"skills/{skill}/{path}"] = z.read(path)

        for src in ("v1", "v2"):
            archive = dest / (SKILL + "-" + src + ".zip")
            source = examples / src
            args = [
                "pack",
                source,
                "--rules",
                rules,
                "--samples",
                examples / "samples",
                "-o",
                archive,
            ]
            scan = call("scan", source, "--rules", rules, expected=1)
            check(scan["findings"], "expected markers in synthetic input")
            preview = call(*args, "--dry-run")
            check(not archive.exists(), "preview wrote a file")
            packed = call(*args)
            check(preview["sha256"] == digest(archive) == packed["sha256"], "different output")
            check(packed["replacement_count"] == 4 and packed["sample_files"] == 2, "mapping count")
            call("verify", archive, "--sha256", packed["sha256"], "--rules", rules)
            with zipfile.ZipFile(archive) as z:
                names = sorted(set(z.namelist()) - {"manifest.json"})
                check(
                    z.read("data/item.json") == (examples / "samples/data/item.json").read_bytes(),
                    "item replacement",
                )
                check(
                    z.read("data/list.csv") == (examples / "samples/data/list.csv").read_bytes(),
                    "table replacement",
                )
            for old in json.loads(rules.read_text(encoding="utf8")):
                check(old.encode() not in archive.read_bytes(), "source marker survived")
            report["packages"].append(
                {
                    "version": packed["version"],
                    "sha256": packed["sha256"],
                    "files": names,
                    "mapped": packed["replacement_count"],
                    "replaced": packed["sample_files"],
                    "residuals": packed["residuals"],
                }
            )
            kit["examples/" + archive.name] = archive.read_bytes()

        for op, n in [("install", 0), ("upgrade", 1), ("rollback", 0)]:
            package = report["packages"][n]
            archive = dest / (SKILL + "-v%d.zip" % (n + 1))
            args = [op, "--root", "library"]
            args += [SKILL] if op == "rollback" else [archive, "--sha256", digest(archive)]
            check(call(*args, "--dry-run")["version"] == package["version"], "preview version")
            changes = None
            if op != "install":
                preview = [*args, "--dry-run", "--changes"]
                counts = call(*preview, "counts")["changes"]
                changes = call(*preview, "files")["changes"]
                check(dict(counts, files=changes["files"]) == changes, "preview disagreement")
                prior = report["steps"][-1]["version"]
                check(changes["from_version"] == prior, "preview source")
                check(changes["to_version"] == package["version"], "preview target")
                call("status", SKILL, "--root", "library", "--expect", prior)
                with zipfile.ZipFile(dest / (SKILL + "-v%d.zip" % (2 - n))) as old:
                    with zipfile.ZipFile(archive) as new:
                        before = set(old.namelist()) - {"manifest.json"}
                        after = set(new.namelist()) - {"manifest.json"}
                        shared = before & after
                        changed = sorted(k for k in shared if old.read(k) != new.read(k))
                paths = {
                    "added": sorted(after - before),
                    "removed": sorted(before - after),
                    "modified": changed,
                }
                check(changes["files"] == paths, "wrong file list")
                for kind, names in paths.items():
                    check(counts[kind] == len(names), "wrong change count")
                check(counts["unchanged"] == len(shared) - len(changed), "unchanged count")
            call(*args)
            current = call(
                "status", SKILL, "--root", "library", "--show-path", "--expect", package["version"]
            )
            snapshot = Path(current["path"])
            check(snapshot.name == current["version"], "directory version")
            with zipfile.ZipFile(archive) as z:
                check(
                    set(z.namelist())
                    == {
                        f.relative_to(snapshot).as_posix()
                        for f in snapshot.rglob("*")
                        if f.is_file()
                    },
                    "extra or missing files",
                )
                for path in z.namelist():
                    check(z.read(path) == (snapshot / path).read_bytes(), "installed bytes")
            rendered = call("probe", SKILL, "--root", "library", "--expect", package["version"])
            check(
                rendered["output"]
                == [
                    "Sample Vessel — 1888\nBy Taylor Reed",
                    "Sample Vessel (1888) — Taylor Reed\nExhibit label | English",
                ][n],
                "wrong sample",
            )
            report["steps"].append(
                {
                    "op": op,
                    "package": n,
                    "version": current["version"],
                    "output": rendered["output"],
                    "history": current["history"],
                    **({"changes": changes} if changes else {}),
                }
            )

    data = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    (dest / "receipt.json").write_bytes(data.encode())
    kit["receipt.json"] = data.encode()
    write_zip(dest / "skillpack-kit.zip", kit)
    values = {p.name: digest(p) for p in sorted(dest.iterdir())}
    page = (ROOT / "web/index.in.html").read_text(encoding="utf8")
    payload = json.dumps(dict(report, artifacts=values), ensure_ascii=False, sort_keys=True)
    page = page.replace(
        "__KIT__", base64.b64encode((dest / "skillpack-kit.zip").read_bytes()).decode()
    )
    page = page.replace("__DATA__", payload.replace("<", "\\u003c"))
    script = page.split("<script>")[1].split("</script>")[0]
    token = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    (dest / "index.html").write_bytes(page.replace("__HASH__", token).encode())
    values["index.html"] = digest(dest / "index.html")
    (dest / "SHA256SUMS").write_bytes(
        "".join(f"{h}  {f}\n" for f, h in sorted(values.items())).encode()
    )
    print(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    output = parser.parse_args().out.resolve()
    output.mkdir(exist_ok=True, parents=True)
    check(not any(output.iterdir()), "choose an empty output directory")
    demo(output)
