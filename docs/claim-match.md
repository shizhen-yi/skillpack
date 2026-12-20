# Both releases have 15 files. Which script changed?

I checked two releases of my Claim Match Skill. Both had the same 15 paths. I wanted to know where to start reviewing the upgrade before running anything from the package.

The preview narrowed it down to three files. The script was [scripts/multipack.py](https://github.com/shizhen-yi/agent-field-checks/blob/v1.8.0/skills/claim-match/scripts/multipack.py). It now prepares a list of questions for suppliers, keeping the facts already supplied. The other two edits were instructions. [Compare the source](https://github.com/shizhen-yi/agent-field-checks/compare/v1.7.0...v1.8.0) to see what changed inside each file.

## Try it with the same releases

Unzip the [Skillpack kit](https://shizhen-yi.github.io/shizhen-yi/skillpack/skillpack-kit.zip). Use Python 3.9+ in that directory. The two ZIPs below are **separate downloads**. Keep them zipped. The tag on the whole collection differs from the version inside each Skill.

| Collection | Skill | Save the attachment as |
| --- | --- | --- |
| [v1.7.0](https://github.com/shizhen-yi/agent-field-checks/releases/tag/v1.7.0) | 1.4.0 | [older.zip](https://github.com/shizhen-yi/agent-field-checks/releases/download/v1.7.0/claim-match.zip) |
| [v1.8.0](https://github.com/shizhen-yi/agent-field-checks/releases/tag/v1.8.0) | 1.5.0 | [newer.zip](https://github.com/shizhen-yi/agent-field-checks/releases/download/v1.8.0/claim-match.zip) |

Place the downloads beside `skillpack.pyz`. Use a fresh `review-store`. Check the hashes against a trusted source before relying on a package. Installing the older snapshot writes to this local store. The two previews only read it.

```sh
python3 skillpack.pyz install older.zip --root review-store --expect-name claim-match --sha256 388681e6c1b3b2247eac90ee72f3ada545240a7f6b827740d7648d0ae2f57576
python3 skillpack.pyz upgrade newer.zip --root review-store --expect-name claim-match --sha256 f4325484951eda13be6318f5ffbbf46dee2fbf9c0d70fa297306f5c5cd132b51 --dry-run --changes counts
python3 skillpack.pyz upgrade newer.zip --root review-store --expect-name claim-match --sha256 f4325484951eda13be6318f5ffbbf46dee2fbf9c0d70fa297306f5c5cd132b51 --dry-run --changes files
python3 skillpack.pyz status claim-match --root review-store --expect 1.4.0
```

The `changes` object should show **0 added, 0 removed, 3 modified, 12 unchanged**. The second preview adds the paths `SKILL.md`, `format.md` and `scripts/multipack.py`. The last command checks that 1.4.0 is still active.

## Switch and reverse it

If you want to try the change in this isolated store, upgrade and then inspect the proposed rollback.

```sh
python3 skillpack.pyz upgrade newer.zip --root review-store --expect-name claim-match --sha256 f4325484951eda13be6318f5ffbbf46dee2fbf9c0d70fa297306f5c5cd132b51
python3 skillpack.pyz rollback claim-match --root review-store --dry-run --changes files
python3 skillpack.pyz status claim-match --root review-store --expect 1.5.0
```

The direction now reads `1.5.0 → 1.4.0`. The same three files will change. To restore the original snapshot, run

```sh
python3 skillpack.pyz rollback claim-match --root review-store
python3 skillpack.pyz status claim-match --root review-store --expect 1.4.0
```

Both snapshots remain available. Skillpack compares payloads without executing the scripts. The result says nothing about which copy an agent host loaded.

[Did the preview point you to the right file?](https://shizhen-yi.github.io/shizhen-yi/feedback/?project=skillpack&lang=en&task=upgrade) For this public example, share the step, expected count and observed count. Please keep private paths, logs and packages off the thread.

## 中文复现

两版 Claim Match 都有 15 个文件，连文件名也完全相同。实际变动的有 3 个，其中 `scripts/multipack.py` 新增了导出供应商追问清单的能力。审查时可以从这份脚本开始。

解压[工具包](https://shizhen-yi.github.io/shizhen-yi/skillpack/skillpack-kit.zip)，按上表单独下载两份压缩包，改名为 `older.zip` 和 `newer.zip`，放在 `skillpack.pyz` 旁边。用 Python 3.9 或以上版本在该目录执行第一组命令，使用全新的 `review-store`。集合标签与 Skill 版本不同，请按表格对应。

第一组安装旧版并做两次预演。先核对新增 0、移出 0、修改 3、不变 12，再看文件名。此时仍启用 1.4.0。第二组实际升级并预演回退，此时仍启用 1.5.0。第三组才执行回退并核验 1.4.0。整个过程只操作本机独立版本库。使用自己的包时，请勿公开文件名、日志或文件内容。
