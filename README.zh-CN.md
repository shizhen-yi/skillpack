# Skillpack · Skill 打包、脱敏与回退工具

[English](README.md) · [看一次完整升级与回退](https://shizhen-yi.github.io/shizhen-yi/skillpack/?lang=zh) · [下载离线工具包](https://shizhen-yi.github.io/shizhen-yi/skillpack/skillpack-kit.zip)

准备分享一份 Skill 时，怎样把客户数据换成虚构样本，还能让表格、引用和模板继续工作？新版出了问题，怎样证明旧版文件和输出都已恢复？

Skillpack 把这两件事做成了一套本地命令。支持 macOS、Linux 和 Python 3.9 及以上版本，只用标准库。运行时无需联网、模型或账号。

## 用虚构展签试一次

下载离线包，解压后按 [START.md](docs/START.md) 操作。也可在源码根目录直接运行 `python3 tools/build.py`。后者会在临时目录里完成打包、安装、升级、回退，每一步另开进程读取样例，对比归档和安装位的所有文件。

| 动作 | 重新读取的版本 | 展签第一行 | 引用文件 |
| --- | --- | --- | --- |
| 安装 | 1.0.0 | Sample Vessel — 1888 | legacy.md |
| 升级 | 1.1.0 | Sample Vessel (1888) — Taylor Reed | style.md |
| 回退 | 1.0.0 | Sample Vessel — 1888 | legacy.md |

打开 `dist/index.html` 回看结果，或查看[实测回执](docs/receipt.json)。再次构建请用 `--out` 指定新目录。

## 处理自己的 Skill

先用干净目录准备待发布文件。将私有映射表、原始数据和备份保存在公开仓库之外。以下命令在源码根目录运行。

```sh
python3 -m skillpack scan examples/v1 --rules examples/rules.json
python3 -m skillpack pack examples/v1 --rules examples/rules.json --samples examples/samples -o first.zip --dry-run
python3 -m skillpack pack examples/v1 --rules examples/rules.json --samples examples/samples -o first.zip
python3 -m skillpack verify first.zip --rules examples/rules.json --expect-name gallery-label --expect 1.0.0
```

第一条有意返回 1，说明命中了虚构标记。报告使用相对路径排序后的文件序号，避免打印原文。其余命令先替换两份数据文件，再处理四处标记，最后对归档重新校验。已有输出文件不会被覆盖。

- [规则表](examples/rules.json)按字面同时替换字符串。命中 JSON 键、CSV 表头、常见模板变量或改变 Markdown 表格竖线数时会阻止发布。换表目录按相同相对路径组织。CSV 核对表头、列宽和行数，JSON 核对键、类型和数组长度。未指定替换的数据文件仍会保留。
- `--rules` 和 `--samples` 均为可选。缺版本的 Skill 可加 `--version 1.0.0`，只写入发布副本。建议参照[样例](examples/v1/SKILL.md)使用 `metadata.version`。当前支持简单的单行字段和 UTF-8 文本，遇到二进制、链接、隐藏文件等会停下。
- 自动扫描只能发现已配置的内容和常见模式。普通词语、业务数字和组合信息仍可能泄露。发布前需本地复核全部文件和样例，尤其是脚本、服务说明及派生文档。

## 切换版本

```sh
python3 -m skillpack pack examples/v2 --rules examples/rules.json --samples examples/samples -o second.zip
python3 -m skillpack install first.zip --root demo-store
python3 -m skillpack probe gallery-label --root demo-store --expect 1.0.0
python3 -m skillpack upgrade second.zip --root demo-store --dry-run
python3 -m skillpack upgrade second.zip --root demo-store
python3 -m skillpack status gallery-label --root demo-store --expect 1.1.0
python3 -m skillpack probe gallery-label --root demo-store --expect 1.1.0
python3 -m skillpack rollback gallery-label --root demo-store
python3 -m skillpack probe gallery-label --root demo-store --expect 1.0.0
```

版本库保存完整快照，并将当前版本和回退历史一起切换。`status` 核对所有留存快照。`--show-path` 可显示完整路径，避免把它贴到公开报告中。收到外部包后，可在验证和安装时用 `--sha256` 核对从可信渠道取得的摘要。

`probe` 使用可选的 `probe.json` 和本地文本模板，不执行包内脚本。工具管理独立目录，未接管任何宿主。实际宿主加载的版本需单独验证。遇到锁或损坏的快照，请保留整个目录，用可核实的旧包在新目录恢复。

配套的 [Skillpack Prepare](skills/skillpack-prepare/SKILL.md) 和 [Skillpack Release](skills/skillpack-release/SKILL.md) 分别指导发布准备和升级恢复，均需要命令行工具。[格式与限制](docs/format.md)列出支持的文件类型、容量上限及恢复步骤。
