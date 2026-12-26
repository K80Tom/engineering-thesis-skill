# Engineering Thesis Skill

**按本校规范、自己的研究材料，逐节写一篇有证据的工科学位论文。**

适用于高校模板不一、研究形式不同的学生。无需先发表小论文。可以从设计说明、实验表、开题报告或一份空模板开始。项目状态保存在论文目录中，换课题或升级工具时可独立保留。

## 使用路径

| 你提供 | 工具与助手完成 | 可核对的结果 |
| --- | --- | --- |
| Word 模板、PDF 规范、学院补充要求 | 提取常见规则、观察样式、标出冲突 | 每项候选规则及原段落或物理页位置 |
| 小论文、研究笔记、工程文档 | 区分研究问题、工作、贡献与局限 | 研究条目、证据短句和来源 |
| Excel、CSV 或结构适用的 PDF 表 | 按项目定义核算差值与变化方向 | 全量明细、最优值和未改善的工况 |
| 现有 Word 主稿 | 按范围统计汉字，核对部分格式与编号 | 章节计数、差异和未核实项 |
| 本次写作目标 | 按研究类型组装上下文 | 单节稿、修改依据、预答辩问题或核验副本 |

## 安装

将 Release 的安装包解压到 Codex 技能目录，确认 `~/.codex/skills/engineering-thesis-skill/SKILL.md` 存在。也可从完整源码安装。安装包只含运行文件，源码仓库另含测试及虚构案例。保留已有安装以便回退。使用 Python 3.11 或更高版本。

```sh
K="$HOME/.codex/skills/engineering-thesis-skill"
V="$HOME/.local/share/engineering-thesis-skill/venv"
python3 -m venv "$V"
"$V/bin/python" -m pip install -r "$K/requirements.txt"
```

Windows 可用 `py -3.12 -m venv .venv`，再用 `.venv\Scripts\python.exe -m pip install -r requirements.txt`。在新对话中选中个人论文目录，按需添加文件。

> $engineering-thesis-skill 读取我给的学校模板和实验记录。先区分学校硬性要求与个人目标，标出冲突，提出与我实际研究工作匹配的目录，不修改主稿。

> 只起草本节，注明哪些结论需要补充数据。根据当前进度检查已有文字，不把同学的示例内容带入我的论文。

## 只有一篇小论文也可以先评估研究空间

> $engineering-thesis-skill 这篇是我目前的全部成果。请先判断要补实验还是有独立问题值得做。优先谷歌学术，比较近三年相关方法，给出候选、可行的融合思路、最小验证和章间过渡。若融合不成立，请解释原因。不要修改我的论文。

[研究拓展流程](references/innovation.md) 先回到原文定位证据，再用可用的检索工具找已有工作和反例。默认优先 Google Scholar，可指定“只查 IEEE Xplore”“优先知网”或“只看本地资料”。受限会说明实际来源。组合后另查最相近的方法，列出重合风险。建议可能是先核实一个前提或补一项对照。

助手可以用 `context ideas`、`ideas --init` 和 `ideas` 建立项目内的检索计划、核对文献和候选编号、输出 `.thesis/generated/ideas.md`。脚本本身不联网，不需要搜索密钥。研究设想与已核实的成果分开管理，默认不进正文。

## 架构与依据

[核心指令](SKILL.md) 负责选择任务和范围。[项目规则](references/project.md) 解释提取、复核和增量更新。[研究证据](references/evidence.md) 说明实验和引用位置如何建档。可按需组合 [算法](references/domains/algorithm.md)、[软件系统](references/domains/software-system.md)、[工程设计](references/domains/engineering-design.md)、[建模仿真](references/domains/modeling-simulation.md) 和 [实验研究](references/domains/experimental-research.md)。

1. `init` 在独立论文项目中建立 `.thesis/`，收集指定来源和可核实规则。项目配置以 YAML 保存，JSON Schema 校验。脚本不改写安装目录。
2. 助手阅读原始证据，整理研究条目、实验表和个人决定。自动索引没有权力判定研究创新或学位资格。
3. `scan` 校验映射并生成报告。来源变化时先展示待核对差异，保留人工决定。`context` 只加载当前项目和指定任务的信息。
4. 按 [写作指引](references/writing.md) 逐节审阅、[核查](references/review.md)，需要时按 [Word 指引](references/word.md) 在副本中替换获准的普通段落。

## 离线演示

在源码根目录使用已装依赖的 Python 运行。演示目录应为空且位于仓库之外。

```sh
P="$(mktemp -d)"
python scripts/thesis.py --project "$P" init --source examples/measurements.csv --domain software-system
cp examples/metrics.yaml examples/research.yaml "$P/.thesis/"
python scripts/thesis.py --project "$P" scan
python scripts/thesis.py --project "$P" context results --item queue
```

两个虚构工况的延迟均减少 20%。没有学校模板，摘要和正文不附加任何默认字数。见 `.thesis/generated/report.md`。

## 使用边界

- 程序在本机解析文件，不主动联网。对话中交给模型的材料仍受所选平台的数据处理方式约束。请遵守学校和项目的保密、学术诚信与生成式工具使用要求。
- 文本层 PDF、DOCX、TXT、Markdown、CSV、TSV、XLSX 可建立索引。扫描件、复杂跨页表、合并单元格、浮动内容及公式需要原页复核。PDF 数值解析仅限经过映射的特定表形。
- 汉字估算与文字处理软件统计口径可不同。版式检查只针对已解析属性及代表文本，不能保证所有字体、域代码、题注或分页。不要用报告代替学院审核。
- 学位层次、作者、个人课题、原始文件、真实实验结果和写作记录应保存在独立的本地项目。未提供的数据保持缺失。

## 开发与发布

`python -B -m unittest discover -s tests -v` 运行合成项目测试。`python -B tools/package.py dist` 构建可复现 ZIP 与校验文件，输出目录需无同名文件。发布清单限定在 tools/package.py 内。新文件需经人工审核后加入清单。

工具不定时检查、不自动提交或推送。本地开发者主动推送主分支后，GitHub Actions 执行检查。只有指定公共仓库的 main 推送通过测试才允许发布，外部合并请求仅运行只读验证。
