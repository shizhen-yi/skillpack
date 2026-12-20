# Skillpack · Quick start / 快速上手

Unzip the kit and run the commands from its directory with Python 3.9 or later. Use a fresh, dedicated directory for the store. The example uses invented exhibit records. No network connection or third-party packages are required.

解压后在当前目录执行。需要 Python 3.9 或以上版本。请使用新的演示目录。所有展品均为虚构，脚本只操作指定的本地版本库，原有宿主的配置保持不变。

```sh
python3 skillpack.pyz verify examples/gallery-label-v1.zip
python3 skillpack.pyz install examples/gallery-label-v1.zip --root demo-store
python3 skillpack.pyz probe gallery-label --root demo-store --expect 1.0.0
python3 skillpack.pyz upgrade examples/gallery-label-v2.zip --root demo-store --dry-run --changes counts
python3 skillpack.pyz upgrade examples/gallery-label-v2.zip --root demo-store --dry-run --changes files
python3 skillpack.pyz upgrade examples/gallery-label-v2.zip --root demo-store
python3 skillpack.pyz probe gallery-label --root demo-store --expect 1.1.0
python3 skillpack.pyz rollback gallery-label --root demo-store --dry-run --changes files
python3 skillpack.pyz rollback gallery-label --root demo-store
python3 skillpack.pyz probe gallery-label --root demo-store --expect 1.0.0
```

Pause after each dry run. In the upgrade preview `references/legacy.md` leaves the active set and `references/style.md` takes its place. The rollback preview reverses them. For your own Skill, start with `--changes counts`. Keep the filenames from `--changes files` private. Remove both `--dry-run` and `--changes` with its value to switch.

每次预演后先停下看结果。升级时，`references/style.md` 取代 `references/legacy.md`。回退时，两个文件的增减方向正好相反。自己的 Skill 先用 `--changes counts` 看统计。`--changes files` 展示的文件名请保留在本机。确认切换时，去掉 `--dry-run` 和 `--changes` 及其参数。

The first and last labels must match. Compare the middle label with `receipt.json`. The sample uses a simple text template. Skillpack never executes bundled scripts. The `skills` folder contains two optional assistant procedures that use this CLI. Keep the CLI available when you use them.

首尾展签应完全一致。中间的新版输出可与 `receipt.json` 核对。工具只加载本地样例和模板。`skills` 下的两个操作 Skill 需要配合命令行工具使用。实际宿主是否已切换需另行检查。

A broken Markdown link reports a file ID and a line in the prepared copy. To see the relative document name on your machine, repeat `verify` with `--show-file`. Keep that output private.

遇到断链，报错会显示文件编号和打包副本中的行号。在本机复查时给 `verify` 加上 `--show-file` 可查看相对文件名，请勿公开这份输出。

[Read the guide and get the editable examples / 说明与可编辑样例](https://github.com/shizhen-yi/skillpack)
