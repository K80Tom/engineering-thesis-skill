# Engineering Thesis Skill · 工科学位论文写作助手

把学校模板、小论文和实验记录交给 Codex，**按本校要求逐节写中文学位论文**。从一张实验表开始也可以。你决定写哪一节，助手给出草稿、证据位置和需要核实的问题。

**[下载最新安装包](https://github.com/K80Tom/engineering-thesis-skill/releases/latest/download/engineering-thesis-skill.zip)** · [功能模块](#功能模块) · [安装与验证](#安装与验证) · [第一次使用](#第一次使用) · [工作流程](#工作流程) · [案例演示](#案例演示) · [整体架构](#整体架构) · [代码分层](#代码分层)

> **只有一篇小论文，可以直接写吗？** 可以。按已有成果组织章节，论文篇数不会触发新方向调研。只想检查摘要、核对数据或模拟答辩时，直接说这次要做什么即可。

## 功能模块

| 你现在想做什么 | 可以提供什么 | 你会拿到什么 |
| --- | --- | --- |
| 看懂学校要求 | 学校 Word 模板、学院 PDF 规范、学位类型 | 带原文位置的规则清单，区分硬性要求、模板示例和冲突项 |
| 把研究工作整理成目录 | 小论文、开题报告、设计说明或实验记录 | 每章要回答的问题、可用证据、建议结构和篇幅 |
| 小论文转章节 | 已有论文、贡献归属和目录 | 每项工作的作用、共用内容、章首问题与章末结论 |
| 写绪论与研究现状 | 研究问题、可用文献或检索范围 | 按技术路线比较机制、前提、结果与研究缺口 |
| 跨章节核对 | 论点记录、术语和符号 | 依据变化、影响章节、别名位置和同范围符号冲突 |
| 导师与盲审返修 | 最新手改稿、带批注 Word 或评阅意见 | 逐项定位、补证方案、影响范围和回读记录 |
| 写一节或改一段 | 指定章节、上下文和已有结论 | 可审阅的中文稿，另列证据不足和需要确认的地方 |
| 核对实验结果 | CSV、TSV、XLSX 或可映射的 PDF 表格 | 逐行复算的差值、变化方向，以及没有改善的工况 |
| 核对文献与引用 | 主稿、参考文献表和能查阅的原文 | 编号缺漏、首次出现次序、重复 DOI 线索和待核论点 |
| 检查格式或更新 Word | 学校规则、最新 DOCX 主稿和确认后的文字 | 分章汉字数、部分样式差异，授权后可生成替换副本 |
| 准备预答辩 | 现有章节、数据和研究局限 | 针对论文的追问、回答点评或模拟答辩题库 |
| 探索新方向（可选） | 已有工作、资源限制、检索偏好 | 候选方案、相似工作、可行性对比、最小验证实验与章节衔接建议 |

## 安装与验证

只需改一句话或润色来稿时，装好 Skill 文件夹即可。建档、解析文件和复算需要 **Python 3.11 或更高版本**。下方以 Python 3.12 为例。

### 1. 放好 Skill 文件夹

下载 [Release 中的 engineering-thesis-skill.zip](https://github.com/K80Tom/engineering-thesis-skill/releases/latest)，解压一次。将包含 `SKILL.md` 的整个 `engineering-thesis-skill` 文件夹移到下表所示位置。父目录不存在时先创建。

| 系统 | 最终应能找到的文件 |
| --- | --- |
| macOS / Linux | `~/.agents/skills/engineering-thesis-skill/SKILL.md` |
| Windows | `%USERPROFILE%\.agents\skills\engineering-thesis-skill\SKILL.md` |

这里使用 [Codex 官方文档的用户级技能目录](https://developers.openai.com/codex/skills/)。如果旧版已经能被识别，沿用原目录并对应修改下方的 `K` 路径，避免重复安装。升级前备份旧版，论文资料单独存放。

### 2. 安装依赖并自检

按系统展开一项，在终端逐行执行。命令会为这个 Skill 创建独立环境。纯文本和 CSV 项目只需安装 `"PyYAML>=6.0.2,<7" "jsonschema>=4.20,<5"`。以下命令安装完整依赖，Word、PDF、Excel 解析库会按文件类型加载。

<details>
<summary><strong>macOS / Linux · 终端</strong></summary>

```bash
python3 --version
K="$HOME/.agents/skills/engineering-thesis-skill"
V="$HOME/.local/share/engineering-thesis-skill/venv"
python3 -m venv "$V"
"$V/bin/python" -m pip install -r "$K/requirements.txt"
"$V/bin/python" "$K/scripts/thesis.py" --help
```

</details>

<details>
<summary><strong>Windows · PowerShell</strong></summary>

以下使用 Python 启动器 `py`。如果安装了其他受支持的版本，请将 `-3.12` 改成相应的版本号。

```powershell
py -3.12 --version
$K = "$HOME\.agents\skills\engineering-thesis-skill"
$V = "$HOME\.local\share\engineering-thesis-skill\venv"
py -3.12 -m venv "$V"
& "$V\Scripts\python.exe" -m pip install -r "$K\requirements.txt"
& "$V\Scripts\python.exe" "$K\scripts\thesis.py" --help
```

</details>

看见 `init`、`scan`、`context`、`ideas`、`writing` 五个命令，说明脚本可以启动。在 Codex CLI 或 IDE 扩展里输入 `$` 查找 `engineering-thesis-skill`，或在技能列表中选择「工科学位论文写作」。如未出现，检查文件夹是否多套了一层，再重启 Codex。

**已有项目升级**　保留原目录与配置，替换工具后运行一次 `scan` 即可。无需重新 `init` 或补建写作记录。依赖旧版完整润色字段的脚本，请改用 `context polish --full`。

## 第一次使用

**先建一个独立的论文文件夹，用 Codex 打开它。** 下列文件名只是示例，有哪些放哪些。模板和正在写的主稿请分开标明。

```text
我的论文/
├── 学校模板.docx
├── 学院写作规范.pdf
├── 已有研究.pdf
├── 实验记录.xlsx
└── 学位论文主稿.docx
```

复制下面这段，把学位类型、方向和文件名换成自己的。日常使用直接对话即可，项目配置由助手整理。

```text
$engineering-thesis-skill
我是机械工程学术型硕士，正在准备预答辩。请在当前目录初始化论文项目。
学校模板.docx 和学院写作规范.pdf 是格式依据，已有研究.pdf 和实验记录.xlsx 是我的研究材料。
请先列出适用于我的格式要求及原文位置，标出冲突，再给出目录和每章能用的证据。
本次只用现有材料，不联网，不修改学位论文主稿.docx。
```

下一条可以直接说“沿用刚才的目录，只写第三章第一节。把缺少依据的参数单独列在稿外。” 下次打开同一目录，可以说“读取进度，先告诉我上次确认到哪里，再继续这一节。”

## 工作流程

用自然语言说需求即可。助手按任务决定哪些材料需要读取。

| 你可以这样说 | 助手怎样取材 |
| --- | --- |
| “只压缩这段，保留引文和限定条件。” | 用来稿直接修改，无需打开项目或运行脚本 |
| “统一成项目里的术语。” | `context polish` 读取表达相关的约束、术语、符号和风险提示 |
| “接着 3.2 写 3.3 的实验分析。” | `context results --section 3.3` 根据[写作记录](references/consistency.md)筛选，保留该项研究的条件、证据、反例与局限。缺少明确关联时核对后沿用 `--item ID` |
| “提交前完整复核一遍。” | `scan --full` 强制重解材料，再按任务检查全文数据、引用与格式 |

```mermaid
flowchart TD
    A["说明这次要做什么"] -->|仅修改来稿| M["直接交付修改稿"]
    A -->|使用项目| B["按任务读取规范与研究"]
    B --> C["核对适用规则、冲突和证据位置"]
    C --> D{"这次需要什么？"}
    D -->|写作| E["确定章节目标，起草一节"]
    D -->|审阅| F["核对数据、引用与格式"]
    D -->|主动探索| G["比较候选方向，设计验证"]
    G --> H["单独保存待验证设想"]
    E --> I["学生审阅草稿与核查意见"]
    F --> I
    I -->|确认并要求写入| J["备份并检查 Word 副本"]
    I -->|只看建议| K["保留主稿，记录进度"]
    J --> L["继续下一节或模拟答辩"]
    K --> L
```

**写作、查文献和找新方向可以分开做。** 写研究现状时可单独请求查文献。评估一篇论文能否支撑大论文时，可只核对已有贡献和工作量。只有希望探索新方向时，才进入[研究拓展流程](references/innovation.md)。联网调研默认优先 Google Scholar，数据库偏好可以按项目指定。未验证的设想不会自动进入摘要或已完成成果。

## 案例演示

### 案例一　从两行数据写出一段结果分析

仓库自带一个**虚构的消息队列性能实验**。[研究记录](examples/research.yaml)给出问题和证据位置，[原始数据](examples/measurements.csv)记录两种工况，[指标配置](examples/metrics.yaml)指定延迟以毫秒计，越低越好。

> 请复算两组延迟的变化，写一段实验结果。说明哪一组节省的时间更多，哪些结论还不能下。

| 工况 | 优化前 | 优化后 | 减少的时间 | 相对降幅 |
| --- | ---: | ---: | ---: | ---: |
| 低负载 | 25 ms | 20 ms | 5 ms | 20% |
| 高负载 | 50 ms | 40 ms | 10 ms | 20% |

**示例段落**

> 在低负载和高负载两种工况下，优化配置的响应延迟分别由 25 ms 降至 20 ms、由 50 ms 降至 40 ms。两种工况的相对降幅均为 20%。高负载下延迟减少了 10 ms，减少量是低负载下的两倍。

**稿外核查意见**　原表未提供测试环境、重复次数或误差范围。当前数据可以描述这两组观测值，尚不能支持“所有负载下均显著改善”的结论。

<details>
<summary><strong>在本地复算这个案例（可选）</strong></summary>

安装包只含运行文件。另行下载[仓库源码](https://github.com/K80Tom/engineering-thesis-skill/archive/refs/heads/main.zip)并解压，进入含 `examples/` 的源码根目录。以下命令使用上面配置的 macOS / Linux 虚拟环境和独立临时目录。

```bash
PY="$HOME/.local/share/engineering-thesis-skill/venv/bin/python"
P="$(mktemp -d)"
"$PY" scripts/thesis.py --project "$P" init --source examples/measurements.csv --domain software-system
cp examples/metrics.yaml examples/research.yaml "$P/.thesis/"
"$PY" scripts/thesis.py --project "$P" scan
"$PY" scripts/thesis.py --project "$P" context results --item queue
cat "$P/.thesis/generated/comparisons.tsv"
```

最后两行数据的 `delta` 为 `-20.0`，表示延迟下降。`improvement` 为 `20.0`，表示指标朝更好的方向变化。脚本输出数值和依据，上方段落是助手根据这些记录撰写的示例。

</details>

### 案例二　只有一篇论文，直接规划大论文

> 我只有一篇关于换热器流道设计的小论文。只用论文里的结构参数、仿真和台架试验，帮我排目录，不检索新方法。

如果原文确有这三类证据，可以把同一项工作展开为“绪论 → 传热基础与评价指标 → 流道设计与建模 → 仿真和台架试验对照 → 总结与展望”。如果只有仿真结果，就限定在模型假设内讨论，并标出缺少的实测依据。

### 案例三　只在需要时拓展研究

> 现有系统只测了稳定负载。我还有两周，只有一台测试机。请优先用谷歌学术查近三年的相关工作，比较突发流量测试和故障恢复测试，给出最小实验、放弃条件和适合放入的章节。

助手会说明已有证据能支持什么，再比较两条路线。两项工作回答不同问题时可以只选一项。你也可以指定“仅查 IEEE Xplore”或“只看本地资料”。检索取决于可用工具和数据库权限，受限时会注明实际读到的来源。

### 案例四　预答辩前只检查一章

> 请通读第四章，对照实验表检查单位、变化方向和正文数字。每个问题给出原文位置和修改建议。然后扮演答辩老师，每次只问一个问题，等我回答后再点评。

以案例一为例，第一问可以是“你说高负载下优化效果更好，指绝对减少的毫秒数，还是相对降幅？表中哪两列能支持你的判断？”

### 案例五　从论点追到证据与导师意见

> 第三章和第四章共用一个实验表。只写第三章的结果，保留失败工况。记录主要论点、对照条件和证据位置。导师要求收窄“所有场景均有效”的结论，先列出摘要和总结中要联动检查的地方。

共享文件可在 `metrics.yaml` 为整张表指定 `item`，或用 `columns.item` 映射行内的研究编号。旧映射无法唯一归属的行保留在明细，排除出写作汇总。结果上下文会给出改善、持平、下降数量和改善量分布。Excel 原生百分比可直接读取，普通小数比例需声明 `input_scale: fraction`。详见[证据与数据配置](references/evidence.md)和[实验讨论](references/writing/methods-results.md)。

长期项目用[写作记录](references/consistency.md)串联问题、证据、结论、术语和章节。关键论点核对后绑定版本，文字或依据变化时重回待核范围。版本指纹只用于检测变化，文献能否支持具体结论仍需阅读原文。[处理导师意见](references/revision.md)时可读取标准 Word 批注线索，主稿保持只读。

## 整体架构

**Codex 负责理解和写作，Python 负责可重复的检查，学生负责核实证据与确认修改。** 学校规则和研究记录保存在各自的论文目录中。同一套 Skill 可以服务多个课题，换学校时无需改动通用代码。

```mermaid
flowchart TD
    U["学生指定任务和材料"] --> C["Codex 按 SKILL.md 选择任务"]
    G["references 任务指南与专业指南"] --> C
    C --> T["thesis.py 项目命令"]
    S["schemas 配置结构校验"] --> T
    T --> R["init / scan 建档与复核"]
    T --> X["context 选取本次任务的材料"]
    T --> O["ideas 可选研究拓展"]
    F["本项目的模板、主稿与研究材料"] --> R
    R --> P[".thesis 项目配置与核查结果"]
    P --> X
    O --> Q["独立的设想笔记与报告"]
    X --> A["Codex 回看原文并交付草稿或核查意见"]
    A --> B["学生确认文字和写入范围"]
    B -->|要求替换普通段落| W["word_patch.py 生成 DOCX 副本"]
```

### 学校规则如何进入写作

1. **识别来源。** 学校模板和规范标为 `R1`、`R2`，研究材料标为 `S1`、`S2`。主稿单独登记，避免混用模板范文和学生成果。
2. **提取与核实。** 脚本定位常见条款和样式，助手对照学位类型、年份与原文。两份规范对摘要字数有冲突时，先列出两处依据，暂停使用冲突字段，核实后记录采用哪条规则及原因。
3. **按任务取用。** `context abstract` 取摘要和关键词规则，`context results` 取实验依据、指标和未改善项。传入 `--item` 可限定一项研究。章节筛选 `--section` 限于 `chapter`、`methods`、`results`、`polish`、`introduction` 和 `literature`。个人字数目标与学校要求分开保存。
4. **材料变化后复查。** 更换模板或研究材料后运行 `scan`。先查看变更记录和受影响的证据，核实后才用 `scan --accept-changes` 接受新版本。换一所学校时，为新论文另建目录。

### 一次请求经过哪些模块

以案例一的“核对实验数据并写一节结果分析”为例。下表的子命令都由 `python scripts/thesis.py --project <论文目录>` 调用。

| 步骤 | 执行者 | 数据怎样流动 |
| --- | --- | --- |
| ① 明确口径 | 学生与 Codex | 确认基线、单位、指标方向和变化算法，整理到 `research.yaml` 与 `metrics.yaml` |
| ② 定位记录 | `materials.py` | 读取 CSV，保留来源编号和原始行号，示例中的高负载对应 `S1 row 3` |
| ③ 复算 | `scan` 调用 `evidence.py` | 按 `(40 − 50) / 50 × 100%` 得到 −20%，将两种工况的完整记录写入 `comparisons.tsv` |
| ④ 取证 | `context results --item queue` | 返回该研究的问题、证据与结果摘要。并列最佳值可能只展示一行，写两组对比时要回看明细 |
| ⑤ 写作与审阅 | Codex 与学生 | 对照原表写出段落，另列未报告的实验条件。学生确认后再决定是否写入 Word |

## 代码分层

按职责可以把仓库读成五层。下面的目录树省略了部分文件，点击表中链接可直接查看实现。

```text
engineering-thesis-skill/
├── SKILL.md                       入口与任务选择
├── agents/openai.yaml             名称、简介与默认提示
├── references/                    写作、证据、审稿等任务指南
│   ├── writing/                   论证、章节重组、综述、方法与结果、首尾核对、中文表达
│   └── domains/                   五类工科研究指南
├── scripts/
│   ├── thesis.py                  命令入口与项目调度
│   ├── materials.py               文档读取与定位
│   ├── rules.py                   规范提取与冲突处理
│   ├── evidence.py                实验表复算
│   ├── audit.py                   主稿预检
│   ├── citations.py               显式编号、次序与重复题录线索
│   ├── writing.py                 论点版本、文献关联、术语和批注
│   ├── innovation.py              研究设想核对与报告
│   └── word_patch.py              独立的 Word 段落替换工具
├── schemas/                       八份 JSON Schema
├── examples/                      虚构实验与配置
├── tests/test_thesis.py           自动化测试
├── requirements.txt               Python 依赖
├── tools/package.py               发布清单与安装包构建
└── .github/workflows/release.yml  GitHub Actions 测试与发布
```

| 层次 | 入口与实现 | 职责 |
| --- | --- | --- |
| 1 · 对话入口 | [SKILL.md](SKILL.md) · [openai.yaml](agents/openai.yaml) | 前者规定怎样选任务和控制写入范围，后者提供技能选择器中的展示信息 |
| 2 · 写作与专业指南 | [项目](references/project.md) · [写作](references/writing.md) · [证据](references/evidence.md) · [审稿](references/review.md) · [研究拓展](references/innovation.md) · [Word](references/word.md) | 按当前任务组合专业指南，指导助手解读材料、组织论证和处理缺失信息 |
| 3 · 项目调度 | [thesis.py](scripts/thesis.py) · [schemas/](schemas/) | 以 `--project` 指向独立项目，校验配置和来源，执行 `init`、`scan`、`context`、`writing` 或 `ideas` |
| 4 · 本地处理 | [materials](scripts/materials.py) · [rules](scripts/rules.py) · [evidence](scripts/evidence.py) · [audit](scripts/audit.py) · [innovation](scripts/innovation.py) · [word_patch](scripts/word_patch.py) | 读取、计算、检查和生成文件。`word_patch.py` 单独调用，常规扫描不会替换主稿 |
| 5 · 测试与发布 | [示例](examples/) · [基础测试](tests/test_thesis.py) · [写作记录测试](tests/test_writing.py) · [轻量化测试](tests/test_lightweight.py) · [行为评测](tests/writing-evals.md) · [打包](tools/package.py) · [流水线](.github/workflows/release.yml) | 用虚构材料做回归测试，按清单生成 ZIP 和校验文件，与学生的论文项目隔离 |

<details>
<summary><strong>命令速查 · 从功能定位到代码</strong></summary>

`scripts/thesis.py` 的所有子命令都需要 `--project` 指定论文目录。可以让 Codex 代为执行。只有想手动复算或调试时才需要记住这些参数。

| 子命令 | 用途 |
| --- | --- |
| `init` | 新建一次项目配置并完成首次扫描，尚未整理的研究条目保持为空 |
| `scan`、`scan --full` | 校验文件内容指纹，按依赖复用已验证的结果。加 `--full` 完整复核，两种方式均保留来源变化确认 |
| `context outline` | 读取已确认的章节安排或按研究条目生成的初步建议 |
| `context abstract`、`context methods`、`context results` | 分别准备摘要、方法和结果所需的规则及证据 |
| `context citations`、`context format`、`context review`、`context defense` | 分别准备引用检查、格式检查、通读和答辩材料 |
| `context argument`、`context chapter` | [全文论证](references/writing/argument.md)和[小论文转章节](references/writing/chapter.md) |
| `context introduction`、`context literature` | [绪论、检索与研究现状](references/writing/literature.md)，与创新探索独立 |
| `context polish`、`context polish --full` | [局部中文改写](references/writing/style.md)默认精简。加 `--full` 恢复原有字段，不能同时按章节筛选 |
| `context conclusion` | [总结与展望](references/writing/summary.md) |
| `writing --init` | 创建可选写作记录，不覆盖旧记录 |
| `context consistency`、`context revision` | 证据与术语复查、导师批注及修订意见 |
| `context ideas` | 读取用于探索的已有研究，可加 `--item ID` 限定范围 |
| `ideas --init`、`ideas` | 初始化可选研究笔记，填写后再校验引用关系并生成报告。实际检索由助手调用可用工具完成 |

</details>

### 五种研究类型可以组合

| 研究类型 | 重点核对的问题 |
| --- | --- |
| [算法与验证](references/domains/algorithm.md) | 数据划分是否一致？训练与推理开销、对比实验、消融能否支撑结论？ |
| [软件系统](references/domains/software-system.md) | 每个需求对应哪个设计决策和验收测试？负载与故障条件如何定义？ |
| [工程设计](references/domains/engineering-design.md) | 设计约束如何转化为验收指标？计算值、设计值和实测值有没有混用？ |
| [建模仿真](references/domains/modeling-simulation.md) | 边界条件和简化假设是什么？参数标定和独立验证是否分开？ |
| [实验研究](references/domains/experimental-research.md) | 有多少独立重复？测量误差、异常值和混杂因素如何处理？ |

例如做换热器的同学可以同时用工程设计、建模仿真和实验研究三份指南，让设计约束、仿真预测和台架结果对应起来。

### 项目文件存在哪里

初始化后，**论文目录**里会出现隐藏文件夹 `.thesis/`。需要跨设备继续写时，请备份这个目录和原始材料，并核对文件的相对路径。

| 文件（相对于 `.thesis/`） | 记录内容 |
| --- | --- |
| `project.yaml`、`decisions.yaml` | 材料路径、学位、研究类型、个人目标及已核实的规则选择 |
| `research.yaml`、`metrics.yaml` | 研究条目、原文定位、指标定义和表格列映射 |
| `progress.yaml` | 章节计划、审阅状态与下一步，助手随实际进度维护 |
| `writing.yaml`、`generated/consistency.yaml` | 可选写作记忆和可再生成的核查结果，配置示例见[记录指南](references/consistency.md) |
| `generated/report.md`、`generated/school-rules.yaml` | 项目核查报告、学校条款、适用规则与冲突 |
| `generated/comparisons.tsv`、`generated/audit.yaml` | 逐行实验复算结果与主稿检查结果 |
| `generated/snapshot.yaml` | 最近一次成功扫描的输入版本、依赖和结果指纹。更新进度无需重新解析所有原文件，修改数据或口径会触发整组复算 |
| `ideas.yaml`、`generated/ideas.md` | 可选的检索记录、候选设想与验证计划，和已完成成果分开管理 |

`generated/` 里的文件会重新生成。已确认的决定和进度应记在项目配置里，避免下次扫描时丢失。

## 写作设计参考

本项目按中文工科学位论文的工作流程重新编写指南和脚本。以下公开项目提供了设计思路，无需安装它们。

- [LiuZeyu1119](https://github.com/LiuZeyu1119/chinese-thesis-writing-skills)、[bahayonghang](https://github.com/bahayonghang/academic-writing-skills) 和 [Findddx](https://github.com/Findddx/codex-cn-paper-skills) 的中文论证、章节承接与改写示例。
- [K-Dense](https://github.com/K-Dense-AI/scientific-agent-skills)、[Hoemr](https://github.com/Hoemr/ml-paper-writing)、[WenyuChiou](https://github.com/WenyuChiou/academic-writing-skills) 和 [research2paper](https://github.com/7toCR/research2paper) 的文献综合、论点与结果核查。
- [Microsoft ResearchStudio](https://github.com/microsoft/ResearchStudio)、[ChineseResearchLaTeX](https://github.com/huangwb8/ChineseResearchLaTeX) 的候选方案比较与反证思路。
- [Gusuhanfeng](https://github.com/Gusuhanfeng/academic-writing) 的保守修订与 [Anthropic](https://github.com/anthropics/skills/tree/main/skills/skill-creator) 的场景评测。

## 常见问题

**没有模板或还没发小论文，能开始吗？** 可以先用开题报告、项目说明或已有实验规划目录。未提供的学校要求保持待核实，未完成的研究写成计划。

**可以直接改我的 Word 吗？** “写一版”默认在对话中交稿。需要写入时明确指出文件、位置和确认后的文字。段落替换工具只处理唯一、普通且段内格式一致的 DOCX 正文段落，另存新副本。复杂公式、分节、目录域、修订和实际分页仍需单独核对。

**哪些材料需要人工检查？** 支持读取 DOCX、带文本层的 PDF、TXT、Markdown、BibTeX 文本、CSV、TSV 和 XLSX。扫描页、跨页表格和复杂排版请对照原件。引用编号检查无法证明原文支持某一论断，汉字估算也可能与 Word 或 WPS 的统计不同。

**论文会被传到 GitHub 吗？** 项目脚本在本地处理文件，不自动提交或推送。请将论文项目放在公开仓库外。对话中提供给模型的材料仍受所用平台的数据处理方式约束。联网检索只使用可公开的关键词，遵循学校的保密与学术规范。

<details>
<summary><strong>开发者附录 · 测试与发布</strong></summary>

在源码根目录用已安装依赖的 Python 运行。打包目录中不能已有同名输出文件。

```bash
python -B -m unittest discover -s tests -v
python -B tools/package.py dist
```

[GitHub Actions](https://github.com/K80Tom/engineering-thesis-skill/actions) 对面向 `main` 的拉取请求运行只读测试。指定公开仓库的 `main` 分支收到推送后，通过测试才会[发布 ZIP 和 SHA256SUMS](https://github.com/K80Tom/engineering-thesis-skill/releases)。安装包只含运行文件，源码仓库另含测试、示例与构建工具。

</details>
