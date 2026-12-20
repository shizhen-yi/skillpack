# Format and operational limits

Skillpack 0.1 uses a deliberately small profile for text-only assistant Skills.

## Input

- Use a dedicated directory with a root `SKILL.md`. Supply a single-line name and description inside `---` delimiters, a nonempty body, and preferably a two-space-indented `metadata.version`. A single top-level `version` is also accepted for legacy inputs. External hosts can impose additional restrictions.
- Names use lowercase ASCII letters, digits and single hyphens, up to 64 characters. Avoid numeric-only names, device names and YAML booleans. Use three decimal version components, each up to nine digits, without leading zeroes. The parser supports single-line scalars, double-quoted JSON strings and single-quoted strings. No YAML tags, aliases, folded values or arbitrary nested mappings. Use the [example](../examples/v1/SKILL.md) as a starting point.
- Keep at most 256 UTF-8 files, 2 MiB per file and 8 MiB in total. Paths allow 16 components and 220 UTF-8 bytes. Use md, txt, csv, json, yaml, yml, py, sh, js, ts, html, css, toml or ini. Exclude hidden entries, symlinks, empty folders, binary data, device names, incompatible filenames and case collisions. Root `manifest.json` is reserved. Unsupported entries stop packing so omissions are visible.
- Relative Markdown links in simple inline links and reference definitions must resolve to included files. External HTTP links and section fragments are not fetched or tested. Complex Markdown syntax, implicit paths in prose, arbitrary YAML, scripts and HTML links need manual review.
- Optional [probe.json](../examples/v1/probe.json) declares the matching name and version plus paths to a flat JSON object and a text template. Use `$field` placeholders. The sample output is limited to 4,096 characters. Compare output with an independently specified expectation.

## Locate a Markdown link

When the prepared package contains a missing or unsafe local Markdown reference, the CLI exits with 2. It reports a document ID and a one-based line number. For example, an error with `"file_id": "f003"` and `"line": 2` refers to line 2 of the third file in sorted relative-path order, including non-Markdown files but excluding the generated root manifest. Adding or renaming a file can change the IDs.

- The line points to the destination in the prepared document. Supplying `--version` can add one or two lines to the header in the copy. The source stays unchanged.
- Use `--show-file` on `pack` or `verify` to include the relative filename in that error. It also works during store operations that validate a package. The CLI omits the link text and destination. Treat filenames as sensitive.
- Use `[guide](<references/user guide.md>)` or `[guide]: <references/user guide.md>` for a path with spaces. Check the filename, capitalization and location relative to the document. The link check skips closed top-level fenced examples. Start with at most three spaces and at least three backticks or tildes. Close with the same character repeated at least as many times and only trailing whitespace. Unclosed blocks stay subject to link checks. The scanner still inspects the whole file for private strings. Inline code spans, indented examples and nested Markdown constructs may still require manual review.
- `scan` checks for leftover sensitive data. Use `pack --dry-run` to check packaging and links.

## Redaction

Keep mapping files outside the source. Use 1–256 nonempty literal string pairs. Mappings run simultaneously and case-sensitively. Overlapping keys and replacements that reintroduce keys are refused. The residual search also checks case-folded keys. Inspect ambiguous matches manually. Never assume a value is safe just because it looks ordinary.

JSON string values are replaced without rewriting numeric tokens. CSV files must have distinct nonempty headers and uniform row width. Changed CSV quoting may be normalized. Header and JSON key edits are blocked. The tool checks common dollar and double-brace variables and Markdown pipe counts. It cannot prove that an edited script, formula, template or narrative remains correct.

Use `--samples` for complete data replacement, before applying literal mappings. Every replacement supplied must match an input path and preserve the structure. CSV checks headers and row count. JSON checks keys, value types and array lengths. Files omitted from the replacement directory remain in the package. Review all of them. A schema match cannot validate synthetic provenance or guarantee anonymity.

The built-in scanner looks for common email addresses, credential assignments, selected token patterns, private key headers, user paths, and common internal host and address patterns. It checks filenames and text, with extra views of JSON, CSV and percent-encoded text. Coverage is incomplete. Do not rely on it to detect every encoding, personal record, host, identifier, or business value. Directories, shell history, backups, browser caches, logs and external systems outside the given source are untouched.

## Release and trust

The canonical, uncompressed ZIP contains root `SKILL.md` and `manifest.json` plus all support files. Entries have sorted paths, fixed timestamps and regular file modes. The manifest records format 1, name, version and the SHA-256 of each payload file. The archive digest is separate. Re-zipping the payload with another tool can invalidate the release. Generic ZIPs and the outer distribution kit are outside this profile.

The verifier checks the manifest, payload, scan and canonical bytes. A person who replaces a whole package could also replace its manifest. Require an independently trusted digest with `--sha256` and check identity with `--expect-name` before deploying a received file. No publisher signatures are supplied. Review code before using it in a host.

## Local store

`ROOT/NAME/state.json` records the current version, rollback stack and snapshot digests. Each `versions/X.Y.Z` holds a complete copy. A local directory lock serializes cooperating writers. An upgrade must be newer than the active version. A previously used version can be reactivated only with identical content. Rollback pops the stack and retains the newer snapshot. Status checks all retained snapshots.

The installer checks files before committing one atomic state-file replacement. Use a local filesystem supporting hard links and atomic rename, with no untrusted writers. This is a local release manager with no operating-system sandbox, power-loss guarantee, host registration or automatic backup pruning. Dry runs take no lock and cannot reserve a future switch. Keep a separate copy of verified archives.

If interrupted, establish that no writer remains. Preserve the entire store, including any lock or partial snapshot. If checks fail, recover a known-good archive into a fresh root and compare the probe before using it. Avoid deleting evidence to force a rollback.

### Preview the active files

Only `upgrade` and `rollback` accept `--dry-run --changes counts` or `--dry-run --changes files`. Using `--changes` on a write fails. Omit it for the original receipt. Both modes validate all snapshots and add a `changes` object to the dry-run receipt.

- `from_version` is active now. `to_version` would become active after the switch.
- `added` and `removed` count paths entering and leaving the active set. A rename counts as one of each. Older snapshots stay on disk.
- `modified` counts shared paths whose file digests differ. `unchanged` counts shared paths with matching digests. The generated `manifest.json` is excluded.
- Only `files` includes `changes.files`. It holds three sorted path lists for `added`, `removed` and `modified`. Neither mode includes the file contents or per-file hashes.

Keep path lists local. The ordinary receipt still contains the Skill name, relative snapshot location and version information. Use just the `changes` object from `counts` if you need to share anonymous counts, and review the version numbers first. Comparing files cannot establish whether their changes are safe to run.

CLI results are JSON. Exit 0 indicates success, 1 indicates residual findings and 2 indicates input, state or filesystem errors. Paths are relative to the store by default. Use `status --show-path` only for local inspection. Probe output contains user-supplied sample values.
