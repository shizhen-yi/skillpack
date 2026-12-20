"""Side-by-side snapshots with a single atomic current/history pointer."""

import json
import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path

from .bundle import read_file, read_tree, sha, validate
from .checks import NAME, RESERVED, VERSION, load_json, require


def _bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def _version(v):
    require(isinstance(v, str) and VERSION.fullmatch(v), "invalid snapshot version")
    return tuple(map(int, v.split(".")))


def _base(root, name):
    require(
        isinstance(name, str)
        and len(name) <= 64
        and NAME.fullmatch(name)
        and not RESERVED.fullmatch(name),
        "invalid skill name",
    )
    root = Path(root)
    require(not root.is_symlink() and (not root.exists() or root.is_dir()), "invalid store root")
    base = root.resolve() / name
    require(
        not base.is_symlink() and (not base.exists() or base.is_dir()), "invalid skill location"
    )
    return base


def _layout(base, locked=False):
    if not base.exists():
        return False
    expected = {"state.json", "versions"}
    entries = {p.name for p in base.iterdir()}
    if locked:
        entries.discard(".lock")
    require(".lock" not in entries, "store is locked")
    if not entries:
        return False
    require(
        entries == expected
        and not (base / "versions").is_symlink()
        and (base / "versions").is_dir(),
        "unrecognized or incomplete store",
    )
    return True


@contextmanager
def _transaction(base, dry_run, existing=True):
    if dry_run:
        yield _layout(base)
        return
    if existing:
        require(base.is_dir(), "install the skill first")
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = base / ".lock"
    try:
        lock.mkdir(mode=0o700)
    except FileExistsError:
        raise ValueError("store is locked") from None
    try:
        yield _layout(base, locked=True)
    finally:
        lock.rmdir()


def _save(base, state):
    """Only this final rename makes staged files current."""
    data = _bytes(state)
    require(len(data) <= 1024 * 1024, "state too large")
    handle, tmp = tempfile.mkstemp(dir=base, prefix=".pending-")
    try:
        with os.fdopen(handle, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, base / "state.json")
    finally:
        Path(tmp).unlink(missing_ok=True)


def _verify(folder, name, version, expected):
    require(folder.is_dir() and not folder.is_symlink(), "missing or linked snapshot")
    raw = read_file(folder / "manifest.json")
    require(sha(raw) == expected, "snapshot manifest changed")
    files = read_tree(folder, snapshot=True)
    manifest = validate(files, name, version)
    require(_bytes(manifest) == raw, "snapshot file set changed")
    return manifest["files"]


def _load(base, verified=None):
    state = load_json(read_file(base / "state.json", 1024 * 1024))
    require(
        isinstance(state, dict)
        and set(state) == {"current", "history", "snapshots", "name"}
        and state["name"] == base.name
        and isinstance(state["history"], list)
        and isinstance(state["snapshots"], dict),
        "invalid store metadata",
    )
    snapshots = state["snapshots"]
    for v, digest in snapshots.items():
        _version(v)
        require(
            isinstance(digest, str) and re.fullmatch("[0-9a-f]{64}", digest),
            "invalid snapshot fingerprint",
        )
    stack = state["history"] + [state["current"]]
    numbers = [_version(v) for v in stack]
    require(
        all(v in snapshots for v in stack) and numbers == sorted(set(numbers)),
        "inconsistent version history",
    )
    versions = base / "versions"
    require({p.name for p in versions.iterdir()} == set(snapshots), "untracked or missing snapshot")
    for v in snapshots:
        hashes = _verify(versions / v, base.name, v, snapshots[v])
        # Only the active snapshot and its predecessor can be preview endpoints.
        if verified is not None and v in stack[-2:]:
            verified[v] = hashes
    return state


def _preview(mode, allowed):
    if mode is None:
        return None
    require(
        allowed and mode in ("counts", "files"),
        "use --changes counts or files with --dry-run on upgrade or rollback",
    )
    return {}


def _changes(mode, source, target, before, after):
    """Compare verified payloads. Never include per-file hashes or file contents."""
    shared = before.keys() & after.keys()
    names = {
        "added": sorted(after.keys() - before.keys()),
        "removed": sorted(before.keys() - after.keys()),
        "modified": sorted(path for path in shared if before[path] != after[path]),
    }
    result = {
        "from_version": source,
        "to_version": target,
        "unchanged": len(shared) - len(names["modified"]),
        **{key: len(paths) for key, paths in names.items()},
    }
    if mode == "files":
        result["files"] = names
    return result


def _receipt(base, state, dry_run=False):
    history = state["history"]
    version = state["current"]
    return {
        "name": base.name,
        "version": version,
        "previous": history[-1] if history else None,
        "history": history,
        "path": str(base / "versions" / version),
        "dry_run": dry_run,
    }


def _stage(base, state, manifest, files):
    versions = base / "versions"
    target = versions / state["current"]
    created_versions = not versions.exists()
    created_target = False
    temp = None
    try:
        if created_versions:
            versions.mkdir(mode=0o700)
        if not target.exists():
            temp = Path(tempfile.mkdtemp(dir=versions, prefix=".snapshot-"))
            for path, data in files.items():
                dest = temp / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
            (temp / "manifest.json").write_bytes(_bytes(manifest))
            _verify(temp, base.name, target.name, state["snapshots"][target.name])
            temp.rename(target)
            created_target = True
        _verify(target, base.name, target.name, state["snapshots"][target.name])
        _save(base, state)
    except Exception:
        if created_target:
            shutil.rmtree(target)
        raise
    finally:
        if temp is not None and temp.exists():
            shutil.rmtree(temp)
        if created_versions and not any(versions.iterdir()):
            versions.rmdir()


def deploy(root, manifest, files, *, upgrade=False, dry_run=False, changes=None):
    verified = _preview(changes, dry_run and upgrade)
    require(isinstance(manifest, dict) and {"name", "version"} <= set(manifest), "invalid manifest")
    name, version = manifest["name"], manifest["version"]
    base = _base(root, name)
    require(_bytes(validate(files, name, version)) == _bytes(manifest), "invalid release manifest")
    digest = sha(_bytes(manifest))
    with _transaction(base, dry_run, existing=upgrade) as exists:
        require(exists == upgrade, "use upgrade for installed skills and install for new ones")
        history, snapshots = [], {}
        if exists:
            old = _load(base, verified)
            require(_version(version) > _version(old["current"]), "upgrade needs a newer version")
            history = old["history"] + [old["current"]]
            snapshots = old["snapshots"]
            if version in snapshots:
                require(snapshots[version] == digest, "existing version has different contents")
                _verify(base / "versions" / version, name, version, digest)
        state = {
            "name": name,
            "current": version,
            "history": history,
            "snapshots": {**snapshots, version: digest},
        }
        if not dry_run:
            try:
                _stage(base, state, manifest, files)
            except OSError:
                raise ValueError("could not commit snapshot") from None
        receipt = _receipt(base, state, dry_run)
        if verified is not None:
            source = history[-1]
            receipt["changes"] = _changes(
                changes, source, version, verified[source], manifest["files"]
            )
        return receipt


def rollback(root, name, *, dry_run=False, changes=None):
    verified = _preview(changes, dry_run)
    base = _base(root, name)
    with _transaction(base, dry_run) as exists:
        require(exists, "skill is not installed")
        state = _load(base, verified)
        require(state["history"], "no previous snapshot")
        previous = state["current"]
        state["current"] = state["history"].pop()
        if not dry_run:
            try:
                _save(base, state)
            except OSError:
                raise ValueError("could not commit rollback") from None
        receipt = dict(_receipt(base, state, dry_run), rolled_back_from=previous)
        if verified is not None:
            target = state["current"]
            receipt["changes"] = _changes(
                changes, previous, target, verified[previous], verified[target]
            )
        return receipt


def status(root, name):
    base = _base(root, name)
    require(_layout(base), "skill is not installed")
    return _receipt(base, _load(base))
