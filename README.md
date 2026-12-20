# Skillpack

[中文指南](README.zh-CN.md)

**Two Skill releases. Fifteen files each. Which script changed?**

Skillpack previews what an upgrade or rollback would change before you switch local versions. I tried it on [two releases of Claim Match](docs/claim-match.md). Every filename stayed the same. Three files changed, including a Python script.

You can also replace private data you specify, package the Skill and check the ZIP. Try the museum label below. Select **File names**, then **Roll back**. Watch what happens to `legacy.md` and `style.md`.

**[Preview an upgrade and reverse it →](https://shizhen-yi.github.io/shizhen-yi/skillpack/#upgrade)**

[![Version 1.1.0 uses style.md and puts the maker on line one. Rolling back to 1.0.0 restores legacy.md and the original second line.](docs/rollback-en.png)](https://shizhen-yi.github.io/shizhen-yi/skillpack/#upgrade)

All six files matched the original install, down to the last byte. [See the run record](docs/receipt.json). The demo replays a local template check with fictional data.

## Reproduce the run

Use Python 3.9+ on macOS or Linux. The CLI uses the standard library. No network access, account or model is needed.

### Try the download

Unzip the [offline kit](https://shizhen-yi.github.io/shizhen-yi/skillpack/skillpack-kit.zip) and open the folder containing `skillpack.pyz`. Check the first release without installing it.

```sh
python3 skillpack.pyz verify examples/gallery-label-v1.zip
```

Look for `gallery-label`, version `1.0.0` and `file_count` of 6. To see the label change and come back, follow [START.md](docs/START.md) in the kit. Use a fresh `demo-store`. The kit runs with `python3 skillpack.pyz`.

### Run from source

The commands below use a fresh checkout of this repository. If you see `No module named skillpack` in the download folder, use the kit instructions above.

```sh
python3 tools/build.py
```

That command builds a single-file CLI, checks a dry run against the real archive, installs both releases in sequence and rolls back inside a temporary store. It compares every installed file with the selected ZIP and checks each rendered output. Inspect `dist/receipt.json` and open `dist/index.html` to replay it. Use `--out` with a new directory for another build.

## Package a Skill

Prepare a clean source directory with [SKILL.md](examples/v1/SKILL.md). Keep private mappings, original datasets, unrelated files and release output away from your public repository. Start with the invented [example fixtures](examples).

```sh
python3 -m skillpack scan examples/v1 --rules examples/rules.json
```

The example deliberately triggers findings and exits with status 1. The report contains categories and file numbers in sorted relative-path order. It omits the matched text. The mapping file translates four fictional identifiers. Two entire data files will be replaced with [shape-matched examples](examples/samples).

```sh
python3 -m skillpack pack examples/v1 --rules examples/rules.json --samples examples/samples -o first.zip --dry-run
python3 -m skillpack pack examples/v1 --rules examples/rules.json --samples examples/samples -o first.zip
python3 -m skillpack verify first.zip --rules examples/rules.json --expect-name gallery-label --expect 1.0.0
python3 -m skillpack pack examples/v2 --rules examples/rules.json --samples examples/samples -o second.zip
```

`--rules` and `--samples` are optional. For an unversioned Skill, add `--version 1.0.0` to write `metadata.version` into the copy only. Review the final text, datasets, scripts and filenames before sharing. The scanner cannot infer which plain words, values or combinations are confidential.

### Find a broken link without sharing filenames

If a Markdown link points to a missing file, the error gives a file ID and a line number. To find the document on your own machine, repeat the pack command with `--show-file` and `--dry-run`. For example, with a local source folder named `my-skill` and a fresh output name, run

```sh
python3 -m skillpack pack my-skill -o preview.zip --dry-run --show-file
```

Only the relative document name is added to the error. Keep that output local. For a filename with spaces, use `[guide](<references/user guide.md>)` and include the file. [How to read the line number](docs/format.md#locate-a-markdown-link).

**Writing a Markdown tutorial?** Put placeholder links inside a closed top-level code fence. In the example below, only `guide.md` must ship. The placeholder stays in the document and the privacy scan still reads it.

````md
[Guide](guide.md)

```md
[Example](placeholder.md)
```
````

## Upgrade and recover

Continue with `first.zip` and `second.zip` from the source example above. For the offline kit, use the two gallery archives in [START.md](docs/START.md).

```sh
python3 -m skillpack install first.zip --root demo-store
python3 -m skillpack probe gallery-label --root demo-store --expect 1.0.0
python3 -m skillpack upgrade second.zip --root demo-store --dry-run --changes counts
python3 -m skillpack upgrade second.zip --root demo-store --dry-run --changes files
python3 -m skillpack upgrade second.zip --root demo-store
python3 -m skillpack status gallery-label --root demo-store --expect 1.1.0
python3 -m skillpack probe gallery-label --root demo-store --expect 1.1.0
python3 -m skillpack rollback gallery-label --root demo-store --dry-run --changes files
python3 -m skillpack rollback gallery-label --root demo-store
python3 -m skillpack probe gallery-label --root demo-store --expect 1.0.0
```

Start with `--changes counts`. Expect 1 added, 1 removed, 3 modified and 2 unchanged. Stop after the dry run for a preview only. Use `--changes files` locally to see the affected paths. Keep private filenames out of shared logs. Removed files remain in the older snapshot. [How the counts work](docs/format.md#preview-the-active-files)

Use `--sha256` with a trusted digest on verify, install or upgrade. Use `status --show-path` locally if you need the exact snapshot location. Skillpack manages its own directory. It does not register Skills in a host, modify an existing agent setup or establish which version a running host cached. Confirm actual host loading separately.

## Use with an assistant

- [Skillpack Prepare](skills/skillpack-prepare/SKILL.md) walks through synthetic data replacement, redaction and review.
- [Skillpack Release](skills/skillpack-release/SKILL.md) walks through identity checks, upgrades, probes and recovery.

Each Skill requires the CLI. Keep the private mapping outside the package and give assistants only material they may read. Review the [format, limits and recovery procedure](docs/format.md) before using your own files.

With the Python CLI ready, you can add one assistant to an empty Codex project. Use Node.js, Git and a POSIX shell. The command copies instructions into the project's `.agents/skills` and may overwrite a Skill of the same name. It leaves `skillpack.pyz` and the store for you to set up separately. For upgrades and recovery, substitute `skillpack-release`.

```sh
DISABLE_TELEMETRY=1 DO_NOT_TRACK=1 npx skills@1.11.0 add shizhen-yi/skillpack --skill skillpack-prepare --agent codex --copy
```

## Verify the build

```sh
python3 -m unittest discover -s tests -v
python3 tools/build.py --out check-build
```

The test suite covers incomplete inputs, structural changes, leaks, package integrity, snapshot drift, concurrent writers, interrupted state commits and repeated rollbacks. Our tests use local filesystems. Power-loss recovery and third-party agent runtimes are outside the test scope.
