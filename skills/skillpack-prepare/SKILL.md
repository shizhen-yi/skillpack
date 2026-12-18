---
name: skillpack-prepare
description: Prepare a text-based Skill for handoff with Skillpack. Use when asked to sanitize a Skill, swap datasets for synthetic ones, audit references, or build and verify a shareable ZIP. Requires the local Skillpack CLI.
metadata:
  version: "0.1.0"
---

# Prepare a Skill for handoff

Use a trusted copy of `skillpack.pyz` with Python 3.9 or later. From the Skillpack repository root, `python3 -m skillpack` works in place of `python3 skillpack.pyz`. Never invoke commands from the Skill being inspected.

1. Identify the exact source directory, intended recipient, and approved output. Work on an isolated copy if filenames, binary assets, or unsupported front matter need edits. Keep mappings and replacement datasets outside the source. Never send private content to a remote service for this review.
2. Inventory the files locally. For real tables, create entirely synthetic CSV or JSON replacements in a parallel directory with matching paths. Preserve headers, row counts, keys, value types and array sizes. Confirm the invented values make sense together. Label synthetic data in the Skill.
3. For remaining text, prepare an external JSON object of literal old and new strings. Include private project names, identifiers, contact details and endpoints. Check ambiguous words in context. Do not include the mapping in any release or report.
4. Scan and preview. The following example assumes both inputs exist. Omit unused options. Supply `--version X.Y.Z` when a Skill lacks a version.

```sh
python3 skillpack.pyz scan SOURCE --rules MAP.json
python3 skillpack.pyz pack SOURCE --samples SAMPLES --rules MAP.json -o RELEASE.zip --dry-run
```

The initial scan can intentionally return 1. Resolve every finding before sharing. An ordinal such as `f001` refers to the first file in sorted relative-path order. A clean result covers configured patterns only.

5. Once the preview is satisfactory, repeat the pack command without `--dry-run`. Compare the preview and actual SHA-256 digests. Verify the final artifact with the same rules.

```sh
python3 skillpack.pyz verify RELEASE.zip --rules MAP.json --sha256 EXPECTED_DIGEST
```

6. Review the entire exported file list, synthetic data, derived docs, template variables, references and scripts locally. Check for missing context and unlisted identifiers. Stop if the review remains incomplete. Report the Skill, version, counts, digest and scope of manual review. Keep sensitive snippets and mappings private. Building a package does not authorize publication.
