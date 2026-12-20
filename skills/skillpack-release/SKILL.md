---
name: skillpack-release
description: Inspect, install, upgrade, probe or roll back a Skillpack release in a dedicated local store. Use to check suspected version drift and confirm the sample output after a switch. Requires the local Skillpack CLI.
metadata:
  version: "0.2.0"
---

# Operate a local Skillpack store

Use a trusted `skillpack.pyz` version 0.2.0 or later with Python 3.9 or later. From the repository root, `python3 -m skillpack` is equivalent. Use a dedicated store outside any host's live configuration. Never execute code bundled with a reviewed Skill.

## Preflight

Confirm the intended name, version, trusted artifact digest and store. Use a digest from a trusted channel. If there is no trusted digest, make that clear before relying on the artifact.

```sh
python3 skillpack.pyz verify RELEASE.zip --expect-name NAME --expect VERSION --sha256 DIGEST
python3 skillpack.pyz status NAME --root STORE
```

For a new installation use `install` only after checking that there is no existing installation. A failed status check can also indicate drift or a lock. For an upgrade, record the previous version, file location and sample output. Resolve missing files, version conflicts and stale locks before continuing. Preserve every snapshot.

## Switch and check

```sh
python3 skillpack.pyz upgrade RELEASE.zip --root STORE --expect-name NAME --sha256 DIGEST --dry-run --changes counts
```

Read the source and target versions and all four counts. If a path review is needed, change `counts` to `files` locally. Keep private filenames and contents out of shared reports. Review unexpected removals and edits, especially changes to scripts, before proceeding. Under a request to preview only, stop here. Dry runs do not reserve the store. Repeat the check if the state changed.

For a new installation substitute `install` and omit `--changes counts`. Apply an authorized switch by removing both `--dry-run` and the entire `--changes` option with its value. In a fresh process, check the version again and compare the sample with a known expected output when the Skill has a declarative probe.

```sh
python3 skillpack.pyz status NAME --root STORE --expect VERSION
python3 skillpack.pyz probe NAME --root STORE --expect VERSION
```

A probe renders the local snapshot's sample template. It cannot show which version an external agent loaded. Verify the host separately if required. Report missing probes explicitly.

## Recovery

For an authorized rollback, run `python3 skillpack.pyz rollback NAME --root STORE --dry-run --changes counts`. Compare the target with the recorded previous version. A file removed by an upgrade should appear as added when you reverse that upgrade. Apply by removing `--dry-run --changes counts`. Recheck version and previous output in a fresh process. If stored files have changed, preserve the store and recover a known-good archive in a new empty root. Do not edit the registry by hand or clear a lock without confirming that no writer is active.
