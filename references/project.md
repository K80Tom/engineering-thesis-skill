# 初始化与规则加载

## 运行环境

仅改来稿无需运行脚本。项目工具使用 Python 3.11+，纯文本和 CSV 只需 PyYAML 与 jsonschema。处理 Word、PDF 或 Excel 再加载相应解析库，完整依赖见 requirements.txt。优先沿用已有环境，如 `~/.local/share/engineering-thesis-skill/venv/bin/python`。K 为本 Skill 的根目录，P 为独立论文目录，PY 为解释器。缺少依赖仍可手工核对，说明检查范围。

```sh
"$PY" "$K/scripts/thesis.py" --project "$P" init --template "$P/模板.docx" --source "$P/研究材料.pdf" --degree 硕士 --domain algorithm
"$PY" "$K/scripts/thesis.py" --project "$P" scan
"$PY" "$K/scripts/thesis.py" --project "$P" context abstract
"$PY" "$K/scripts/thesis.py" --project "$P" context results --item work1
```

`init` 只做一次。模板和来源参数都可省略或重复。可加 `--title`、`--school`、`--degree-type`、`--discipline`、`--manuscript`、`--goal`（个人目标汉字数）及多个 `--domain`。未提供的信息保留为空。主稿与源文件只读，配置中的相对路径从 P 解析。添加材料只增补 project.yaml.sources，保留既有标识。跨项目移动时重新核对路径和签名。

## 结构与职责

- `.thesis/project.yaml` 存题目、学位、领域、材料映射和偏好。R1、R2 标学校规范，S1、S2 标研究材料。正文起点特殊可设 `body_start` 为精确标题。
- `decisions.yaml` 只存人工核对的规则和来源。例 `abstract.zh.length: {value: [下限, 上限], basis: "正式文件名、条款和适用范围"}`，上下限实际用整数，单侧不限用 null。不得以个人偏好修改学校事实。字数口径有争议时保留原文。
- `research.yaml` 和 `metrics.yaml` 由你查阅文献、程序、试验记录、数据表后生成，见 [证据核对](evidence.md)。没有小论文也可初始化，凭开题、工程记录或用户陈述建条目，标明验证程度。
- `progress.yaml` 的 sections 记 name、status 和必要的 note。状态为拟议、草稿、已确认、已写入或待修订。outline 按章记录 heading、han、status。只有用户认可才用“已确认”。notes 记更新日期、依据与下一项。切勿把样例或脚本推荐视为已采纳。
- `generated/` 是可再生成的本地结果。index.yaml 提供文件指纹与定位线索。school-rules.yaml 含 active、冲突、逐条依据、原文条款与版式观测。audit.yaml 记录字数、段落差异和显式引用初筛。另有 comparisons.tsv、summary.yaml 与 report.md。不要在生成文件中保存最终决定。

## 动态规则

对 Word 读取实际段落、表格、样式继承、代表文本片段和各节尺寸。PDF 使用文本层。对照摘要、正文、图表、公式、文献、盲审等原条款，特别复核跨行内容、表内规则、学位类别、年份、示例封面、扫描件和条件例外。T 行指表格行，P 为顶层段落序号，p 为 PDF 物理页。脚本仅覆盖常见中文表达，主动补查正文、图示及脚注中未解析的要求，保留原文位置。未知项不可继承其他项目值。出现相互矛盾的明确要求时暂停该项，按适用范围、权威性和修订时间核实。建议性文字只当提示。Word 观测值与书面规则分开比较。

每次 `scan` 读取配置并核对内容指纹。来源索引和证据按文件复用，规则、复算表、主稿检查和写作检查分别按依赖更新。改进度无需重解 PDF。换数据表、指标口径或归属时整组复算，保留跨表查重与反例。解析工具变化或派生文件损坏时重建相应结果。定稿用 `scan --full` 强制重查。

来源增删或内容变化先生成 pending-changes.yaml，核对受影响的文字、样式、项目决定和实验列后，才可用 `scan --accept-changes`。`--full` 也遵守此流程。只更新派生文件。若检查失败，以报错为准，不能沿用陈旧报告。

新增规则决定时，在 value、basis 旁加 source_hashes，按来源 ID 填写 index.yaml 中核实过的 sha256。对应文件变化后旧决定暂停。旧配置缺此字段可继续读取，首次核实后补上指纹。缺少绑定时，任一学校来源增删或变化都会暂停旧决定。否定、例外和学位类别不明时逐条看原文，不能把“不得双面”改写为学校要求双面。原稿章节和已有目录优先于脚本的篇幅建议。

需要长期记录再使用[写作记录](consistency.md)。版本升级后在当前项目重新 scan 即可。不要为更新工具重做 init，不能把真实项目放入发布包。
