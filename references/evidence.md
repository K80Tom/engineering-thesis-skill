# 证据模型与实验复算

1. 查 index.yaml 的候选线索后看原件，不能只看首页或文件名。每个可独立论证的工作一个条目。多个文件可共同支持同一工作，一份资料也可支持多项工作。分清已测、计划、假设与个人贡献。
2. 在 research.yaml 写入 items 和 warnings。示例仅示意字段，先替换为实际来源。

```yaml
items:
  - id: work1
    title: 传输控制算法
    type: algorithm
    sources: [S1]
    problem: 突发请求下的排队延迟
    methods: [优先级调度]
    conditions: [固定负载]
    limits: [未测试跨区域链路]
    evidence:
      - {source: S1, at: p3, quote: "实验条件", claim: 核实测试负载}
warnings: []
```

还可填 contributions、terms、links 字符串列表。定位项使用一行内确实存在的短语。脚本验证短语存在，是否充分支撑论点仍需看上下文。没有来源的陈述用空 sources 并标明依据和缺口。代码、PPT 和图像等未直接支持的材料用可读导出或手动核验，不能擅自运行资料中的命令。

3. 数据表映射写在 metrics.yaml。CSV/TSV 取第一行表头，XLSX 还需 sheet 指定工作表名，公式需核实缓存。每行对应一个工况下的一项指标。重复测量把试次标识纳入 group。符号方向独立于单位。

```yaml
metrics:
  - {name: 延迟, unit: ms, direction: min, mode: relative_percent}
tables:
  - source: S1
    format: sheet
    columns: {metric: 指标, before: 原值, after: 现值, method: 方案, scenario: 工况}
```

absolute 是结果减基准的带符号绝对差，percentage_point 用于 0–100 百分数的百分点差，relative_percent 为相对正基准的百分数变化。delta 是有符号变化，improvement 才按 min 或 max 调整方向。reported 列若映射，须对应有符号 delta。不可比较的实验分表报告，禁止把样本最大值写成平均结果。

**共享数据。** 整张表属于一项研究时在 tables 条目写 `item: work1`。多项共表时在 columns 里增加 `item: 研究编号`，对应列填真实研究 ID。二者只选一个。旧配置中，单项来源按来源归属，共享来源仅在方案名称精确且唯一匹配研究标题或 methods 时归属。无法确认的行保留在 TSV，排除出自动写作汇总。不要仅凭文件名或关键词猜归属。检查统计的分组和分母，按[实验分析](writing/methods-results.md)处理。

**比例。** 百分数指标设 `unit: "%"`。默认 input_scale 为 auto，Excel 原生百分比和文本百分号换算到 0–100，普通数值沿用原尺度。明确为 0–1 小数时设 fraction，普通 0–100 数值可设 percent。混用格式先核实并统一，不能按数值大小猜。reported 是变化值，按差值单位单独读取。默认精确复算，只有原表明确按固定小数位四舍五入时才在指标设 `reported_decimals: 2` 等位数，实际改善量仍按未舍入值计算。

4. 另一种可用格式为 grouped_pdf。仅用于标签清晰、数值均带小数、每个结果都附方向箭头和括号差值的分组表。先查看 PDF 原页和抽取文本，明确顺序后再填以下映射。未匹配应停止核对并转人工或经确认的 CSV，不修改原文数字来迎合解析器。

```yaml
metrics:
  - {name: 效率, unit: "%", direction: max, mode: percentage_point}
tables:
  - source: S1
    format: grouped_pdf
    page: 3
    header_lines: 4
    header_order: [功率, 低负载, 高负载, 效率, 效率]
    group_prefix: "环境:"
    baseline_prefix: "基线:"
    result_prefix: "优化组"
    method: 新调度
    skip_columns: 1
    constant_columns: {功率: 0}
    scenarios: [低负载, 高负载]
    metrics: [效率]
    expected_groups: 2
```

skip_columns 为左侧非指标数值列数，constant_columns 为需不变的零起点列。每个工况按同一 metrics 顺序展开。逐行复核原始表头及最大值、异常值。通过复算仅表示算术自洽，不能替代复现或显著性分析。

定位时，CSV、TSV 的行号含表头，例如 `at: row 3` 对应第二行数据。XLSX 用 `at: 数据表!3`。取证短句按单元格用空格、竖线、空格相连的真实文本填写，例如 `quote: "95.2 | 94.9"`。普通文本用 L 行号，DOCX 用 P 段号或 T 表号加 R 行号，PDF 用 p 页号或 p3:L8。报告列出最优值和未改善工况，摘要与结论同时核对两者及完整明细。
