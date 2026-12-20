# Skillpack · 打包与回退

[English](README.md)

**两个版本都是 15 个文件，升级前怎么知道哪个脚本变了？**

Skillpack 在本机核对两个版本的文件，列出新增、移出、修改和不变的数量。用 [Claim Match 两个公开版本实测](docs/claim-match.md#中文复现)，文件名一个都没变，改动却有 3 处，其中一处在 Python 脚本里。

你也可以指定要脱敏的内容、打包并校验 ZIP。先用展签样例试一次。升级后，作者挪到第一行，排版指南从 `legacy.md` 换成 `style.md`。点「查看文件名」，再切到「回退」，看看哪份指南会回来。

**[在线预演升级和回退 →](https://shizhen-yi.github.io/shizhen-yi/skillpack/?lang=zh#upgrade)**

[![新版展签把作者放在第一行，引用 style.md。回退后，作者回到第二行，legacy.md 也回来了。](docs/rollback-zh.png)](https://shizhen-yi.github.io/shizhen-yi/skillpack/?lang=zh#upgrade)

回退后，6 个文件和首次安装时逐字节一致。[查看运行记录](docs/receipt.json)。页面回放的是用虚构数据做的本地模板检查。

## 在本地复现

macOS 或 Linux 上使用 Python 3.9 及以上版本，只用标准库，无需联网或模型账号。

### 下载后直接试

解压[离线工具包](https://shizhen-yi.github.io/shizhen-yi/skillpack/skillpack-kit.zip)，在有 `skillpack.pyz` 的目录里执行这条命令，先校验旧版，无需安装。

```sh
python3 skillpack.pyz verify examples/gallery-label-v1.zip
```

输出应包含 `gallery-label`、版本 `1.0.0` 和文件数 `file_count` 6。想看展签如何升级再回退，按包内的 [START.md](docs/START.md) 操作，使用新的 `demo-store` 目录。工具包里的命令都以 `python3 skillpack.pyz` 开头。

### 从源码运行

后面的命令在新克隆的仓库根目录执行。如果在解压目录遇到 `No module named skillpack`，回到上面的工具包步骤即可。

```sh
python3 tools/build.py
```

脚本在临时目录中依次打包、安装、升级、回退。每一步都另开进程读取样例，对照压缩包检查所有文件和展签输出。打开 `dist/index.html` 回看结果。再次构建请用 `--out` 指定新目录。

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

### 找到断链在哪一行

打包时遇到失效的 Markdown 链接，默认报错只给文件编号和行号。想知道具体是哪个文档，在自己的电脑上加 `--show-file` 和 `--dry-run` 复查。假设源目录叫 `my-skill`，且当前目录没有 `preview.zip`，运行下面这条命令。

```sh
python3 -m skillpack pack my-skill -o preview.zip --dry-run --show-file
```

报错会额外显示文档的相对路径。请把这份输出留在本机。文件名含空格时可以写成 `[说明](<references/使用 说明.md>)`，并将目标文件一起打包。行号指打包副本中的位置，补写版本信息后可能与原文相差一至两行。

**写教程时，示例链接也要附文件吗？** 用完整的顶层代码块把示例围起来。下面只需附上 `guide.md`。打包后示例原文仍在，脱敏扫描也会检查代码块中的内容。

````md
[指南](guide.md)

```md
[示例](placeholder.md)
```
````

## 切换版本

下面接着使用源码示例生成的 `first.zip`。如果你下载的是离线工具包，请用 [START.md](docs/START.md) 里的两份展签样例。

```sh
python3 -m skillpack pack examples/v2 --rules examples/rules.json --samples examples/samples -o second.zip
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

先看 `--changes counts`。展签应新增 1 个、移出 1 个、修改 3 个，另有 2 个文件不变。只想查看变化，执行完预演就停下。`--changes files` 会列出变动的相对路径，自己的文件名请留在本机。旧快照仍在磁盘上。[统计口径与限制](docs/format.md#preview-the-active-files)

版本库保存完整快照，并将当前版本和回退历史一起切换。`status` 核对所有留存快照。`--show-path` 可显示完整路径，避免把它贴到公开报告中。收到外部包后，可在验证和安装时用 `--sha256` 核对从可信渠道取得的摘要。

`probe` 使用可选的 `probe.json` 和本地文本模板，不执行包内脚本。工具管理独立目录，未接管任何宿主。实际宿主加载的版本需单独验证。遇到锁或损坏的快照，请保留整个目录，用可核实的旧包在新目录恢复。

## 在 Codex 中使用助手

配套的 [Skillpack Prepare](skills/skillpack-prepare/SKILL.md) 和 [Skillpack Release](skills/skillpack-release/SKILL.md) 分别指导发布准备和升级恢复，均需要命令行工具。[格式与限制](docs/format.md)列出支持的文件类型、容量上限及恢复步骤。

已有 Python 命令行工具后，可在空项目中用 Node.js、Git 和兼容 POSIX 的终端安装一个助手。以下命令仅复制助手指令到项目的 `.agents/skills`，可能覆盖同名 Skill。它不会安装 `skillpack.pyz`，也不会创建版本库。需要升级和恢复指导时，把名称换成 `skillpack-release`。

```sh
DISABLE_TELEMETRY=1 DO_NOT_TRACK=1 npx skills@1.11.0 add shizhen-yi/skillpack --skill skillpack-prepare --agent codex --copy
```
