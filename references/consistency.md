# 长期写作记录与一致性检查

简单咨询或一次润色不要求建档。已有项目不需要迁移。只有需要跨会话维护时，按[项目配置](project.md)设置变量。先 `scan`，在没有 `.thesis/writing.yaml` 时执行一次 `"$PY" "$K/scripts/thesis.py" --project "$P" writing --init`。命令拒绝覆盖，学生不用手填配置。编辑后重新 `scan`。

## 按章节取材

- 例如 `context results --section 3.3` 按问题与论点的 sections、章节的 section 和 question 定位研究。数字编号包含下级小节，3.3 不含 3.30。无编号用完整标题。查不到时核实后用 `--item ID`，不能凭目录顺序归属。多项共用一节时分别指定 `--item`，需要整合再取全局记录。
- 局部写作保留该项研究的原始证据、条件、限制与任务所需的反例。写作记录只取相关问题、论点、文献及适用术语和符号。按 uses 回读直接依赖，跨章笔记和完整历史通过不带 `--section` 的任务查看。前后文手改优先。
- `context polish` 只补充表达所需的项目偏好、规则、术语、符号与风险提示。需完整旧版字段用 `context polish --full`。改数据、推断或文献归属时改用相应的证据任务，不能只依赖润色结果。

## 填写方式

各列表都可省略。以下是虚构示例，假定 research.yaml 中的 queue 含证据 `{id: E1, source: S1, at: row 3, quote: "50 | 40", claim: 核对高负载延迟}`。编号在同类记录内唯一，证据 ID 在整个项目唯一。用实际来源换掉示例，不能当作已有事实。

```yaml
goal: 在固定资源下考察请求处理延迟
questions:
  - id: Q1
    item: queue
    problem: 高负载时延迟是否下降
    gap: 现有记录没有说明高负载变化
    mechanism: 对照原配置和优化配置
    contribution: 给出两个负载下的观测
    sections: ["1.3", "3.3", "5.1"]
claims:
  - id: C1
    question: Q1
    text: 高负载延迟由 50 ms 降至 40 ms
    kind: 观测
    evidence: [E1]
    conditions: [高负载]
    limits: [缺少重复试验]
    sections: [中文摘要, "3.3", "5.1"]
    status: 待核
terms:
  - {preferred: 响应延迟, english: response latency, avoid: [响应迟延], first: "1.1"}
symbols:
  - {symbol: t, meaning: 请求处理时间, unit: ms, scope: 第三章}
chapters:
  - {section: "3.3", question: Q1, established: [两种负载的原始观测], uses: ["3.2"], next: 讨论适用范围}
revisions:
  - {id: R1, at: P12, request: 收窄结论, affected: [中文摘要, "3.3"], claims: [C1], status: 待修改}
```

- `relations` 每项写 left、right（两个研究 ID）、kind（并列、递进、互补、共享基础、弱关联）和 basis。多篇共同证据先在同一研究条目登记多个来源。跨研究的综合判断分别绑定相应问题的论点，核对条件后才综合。
- `searches` 每次实际检索记录 id、date（引号包裹日期）、site、query、note（结果、范围、受限情况）。`literature` 每篇记录 id、title、credit（作者、年份、出处）、level（题录、摘要、片段、全文）、theme。按需增加 via（检索 ID）、source（本地 S 编号）、doi、url、version、study（同一研究的多个报告共用）、location、mechanism、conditions、finding、limit、questions（问题 ID 列表）。本地文献无需编造联网记录。综述用 `context literature`，不要把 ideas 中的引文自动转成已核文献。
- 术语与符号可用 items 限定研究。用 preferred 定首选名，short 记缩写，avoid 只列确实容易混用的写法。符号的 scope 写明适用章节，shape 可记录维度。`chapters` 只记已核实的要点与接口。跨会话需要保留确认稿时用 confirmed_file 记项目内相对路径，回读前向最新主稿核实版本。路径本身不能授权读写。
- 返修意见可加 action、proof，状态选待修改、待补证、待确认、已核验或保留原文。已核验必须有回读依据。稿件审阅和写入状态仍由 progress.yaml 管理。`context revision` 的批注只是线索，处理见[返修](revision.md)。

## 怎样核实论点

1. 用 `context consistency` 或 `context argument --item queue`。`needs_review` 是待查文字，`verification` 列出原因、版本指纹 review_token 和影响范围。冲突、假设与计划不进入正文任务的 checked_claims。
2. 对照原页、表格及计算，逐一确认论点的含义、数值、对照、机制归属和边界。evidence 指向本项证据 ID，refs 指向文献 ID。外部文献还要核实题录、阅读层次、支持句与位置。只有题录时不得核准。论点 kind 选观测、设计、推断、假设、计划。推断即使经核对也要保留推断语气。
3. 有冲突写“冲突”。未核写“待核”。确实完成核对后才把当前 review_token 复制为该条 checked，状态改成“已核”，再扫描。不能批量复制指纹来消除提示。它只记录这版内容经过核对，不判断论点真伪。未登记的旧 evidence.claim 仅用作定位说明。
4. 修改论点文字、核对位置、引用材料或观测口径后，旧指纹不再生效。按 affected 或 sections 列出受影响的摘要、章节、图表和修改回复，回读后再更新。在线来源变化需手动更新版本与阅读记录。主稿手改、术语提示和同名符号逐处核对，不批量替换。
5. 查看 `generated/consistency.yaml` 的全部提示。对照最新中英文摘要、图表、正文和结论，逐项核对数值、单位、符号、否定、因果强度和适用条件。脚本只定位已登记的别名、同范围多义符号、版本变化与部分交叉引用，无法证明全文语义一致。
