"""Extract scoped, attributable candidates. Unknown fields remain absent."""

import re
from pathlib import Path

from materials import clean, fingerprint, layout, lines

TOPICS = {
    "abstract.zh": r"中文摘要|摘要正文|摘\s*要",
    "abstract.en": r"英文摘要|ABSTRACT|英文每段",
    "keywords": r"关键词|关键字",
    "acknowledgements": r"致谢",
    "body": r"正文|论文篇幅|全文|字距和行距",
    "references": r"参考文献|引文|引用",
    "figures": r"图题|表题|图、表|三线表|公式",
    "headings": r"一[级級]标题|二级标题|三级标题|章标题",
    "pages": r"页眉|页脚|页码|纸型|纸张|页边距|[单双]面印刷",
    "blind": r"盲审|匿名评审|隐去",
}
NUMBER = r"(\d+(?:\.\d+)?)(万)?"


def bound(s):
    pair = re.search(NUMBER + r"(?:个?[汉文]?字)?(?:到|至|[-~—–－]{1,2})" + NUMBER, s)
    if pair:
        a, x, b, y = pair.groups()
        return [
            int(float(a) * (10000 if x or (y and float(a) < 100) else 1)),
            int(float(b) * (10000 if y else 1)),
        ]
    limits = [None, None]
    for i, expr in enumerate(
        (
            r"(?:不少于|不低于|至少|不得少于)",
            r"(?:不超过|不多于|至多|不得超过|最多|不宜超过)",
        )
    ):
        match = re.search(expr + NUMBER, s)
        if match:
            a, x = match.groups()
            limits[i] = int(float(a) * (10000 if x else 1))
    return limits if any(x is not None for x in limits) else None


DEGREE_TYPES = {
    "学术": r"学术(?:型|学位|硕士|博士)|学硕",
    "专业": r"专业(?:型|学位|硕士|博士)|专硕",
}


def degree_kinds(text):
    return {k for k, pattern in DEGREE_TYPES.items() if re.search(pattern, text)}


def negated(part, keyword):
    # Test the local instruction, not a preceding clause ("不少于…，应加粗").
    for clause in re.split("[,、]", part):
        if keyword in clause and re.search(
            r"不(?!少于|低于|超过|多于)|禁止|禁用|严禁|无需|无须|免用|取消|切勿|请勿|不得",
            clause,
        ):
            return True
    return False


def extract(path, source, degree, degree_type=""):
    facts = []
    notes = []
    section = ""
    issues = []
    for loc, raw in lines(path):
        if not raw:
            issues.append(f"{source} {loc} 缺少可提取文字，需核对扫描页")
            continue
        s = clean(raw)
        if re.fullmatch(
            "中文摘要|摘要|ABSTRACT|英文摘要|致谢|绪论|引言|参考文献|目录", s, re.I
        ):
            section = {
                "中文摘要": "abstract.zh",
                "摘要": "abstract.zh",
                "英文摘要": "abstract.en",
                "ABSTRACT": "abstract.en",
                "致谢": "acknowledgements",
            }.get(s.upper(), "")
        tags = [k for k, v in TOPICS.items() if re.search(v, s, re.I)]
        if (
            tags
            and re.search(
                r"应|须|建议|要求|不得|采用|编排|规定|[0-9]|号字|限|格式|不超过|不得少于|三线表|盲审",
                s,
            )
            and not s.startswith("[")
        ):
            notes.append(
                {"topics": tags, "source": source, "at": loc, "text": raw[:360]}
            )

        def emit(key, value, excerpt):
            facts.append(
                {
                    "key": key,
                    "value": value,
                    "source": source,
                    "at": loc,
                    "text": excerpt[:200],
                    "status": "advisory"
                    if re.search("建议|宜|左右|通常|一般", excerpt)
                    else "explicit",
                }
            )

        if re.match(r"(?i)^KEYWORDS?:", s):
            section = "keywords.en"
        if re.match(r"^(关键词|关键字):", s):
            section = "keywords.zh"
        for part in re.split(
            "[。;]|,(?=(?:[中英]文摘要|关键词|关键字|正文(?:字数|不少于|不超过)|博士|硕士|本科|学术|专业学位|专硕|学硕))",
            s,
        ):
            if not part:
                continue
            kinds = degree_kinds(part)
            if kinds and (len(kinds) > 1 or not degree_kinds(degree_type)):
                issues.append(f"{source} {loc} 需确认适用学位类别：{part[:100]}")
                continue
            if kinds and not kinds.intersection(degree_kinds(degree_type)):
                continue
            if re.search(r"除.+外|例外|另有规定|视情况|特殊情况", part):
                if tags:
                    issues.append(f"{source} {loc} 例外范围需核实：{part[:100]}")
                # Text-only checks already exclude titles; keep a stated body default.
                if not re.search(r"除[^,]*外,(?:正文文字均|全文一律)", part):
                    continue
            scopes = [d for d in ("硕士", "博士", "本科") if d in part]
            if scopes and degree and degree not in scopes:
                continue
            measured = bound(part)
            if measured:
                field = None
                if re.search("关键词|关键字", part) and "摘要" not in part:
                    field = "keywords.count"
                elif "摘要" in part:
                    field = (
                        "abstract.en" if "英文" in part else "abstract.zh"
                    ) + ".length"
                elif "致谢" in part or section == "acknowledgements" and "字数" in part:
                    field = "acknowledgements.length"
                elif re.search("正文|全文|论文篇幅|论文字数", part) and (
                    "字数" in part or re.search(r"\d万?字", part)
                ):
                    field = "body.length"
                elif "参考文献" in part and re.search("篇|条|数量", part):
                    field = "references.count"
                elif section.startswith("abstract.") and "字数" in part:
                    field = section + ".length"
                if field and (
                    not field.endswith(".length") or re.search("字|词", part)
                ):
                    if scopes and not degree:
                        issues.append(f"{source} {loc} 需明确学位层次")
                    elif None not in measured and measured[0] > measured[1]:
                        issues.append(f"{source} {loc} 字段范围需复核")
                    else:
                        emit(field, measured, part)

            def option(keyword, key, value):
                if keyword not in part:
                    return
                if negated(part, keyword):
                    issues.append(
                        f"{source} {loc} {key} 有否定限制，核对原文：{part[:100]}"
                    )
                else:
                    emit(key, value, part)

            if re.search("一律|应|采用|使用|禁止|禁用", part):
                option("三线表", "tables.style", "三线表")
            if "参考文献" in part:
                option("上角标", "references.mark", "上角标")
            if re.search("序号|编号|编码|参考文献|引文", part):
                order = re.search(
                    r"先后顺序|首次(?:引用|出现|引述)(?:的)?顺序|顺序编码", part
                )
                if order:
                    option(order[0], "references.order", "首次引用顺序")
            if "纸型" in part:
                option("A4" if "A4" in part else "a4", "pages.paper", "A4")
            option("双面印刷", "pages.print", "双面")
            option("单面印刷", "pages.print", "单面")
            option("分章连续编号", "figures.numbering", "分章连续编号")
            if "页码" in part:
                option("罗马数字", "pages.front_numbering", "罗马数字")
            option("无网格", "body.grid", False)
            zone = section
            if re.match(r"(?i)^KEYWORDS?:", part):
                zone = "keywords.en"
            elif re.match(r"^(关键词|关键字):", part):
                zone = "keywords.zh"
            elif re.match(r"(?i)^TYPEOFTHESIS:|^论文类型:", part):
                zone = ""
                section = ""
            elif "英文每段" in part or "英文摘要" in part:
                zone = "abstract.en"
            elif "中文摘要" in part:
                zone = "abstract.zh"
            elif "摘要正文" in part:
                zone = "abstract.zh"
            elif "全文" in part or "正文:" in part or "字距和行距" in part:
                zone = "body"
            for k, label in enumerate(("一级标题", "二级标题", "三级标题"), 1):
                if label in part:
                    zone = "heading." + str(k)
            if not zone:
                continue
            for keyword in ("空两个字符", "缩进2字符"):
                option(keyword, zone + ".indent_chars", 2)
            option("顶格", zone + ".indent_chars", 0)
            spacing = re.search(r"(\d+(?:\.\d+)?)倍行距", part)
            if spacing:
                option(spacing[0], zone + ".line_spacing", float(spacing[1]))
            font = re.search("黑体|宋体|楷体|仿宋|微软雅黑|TimesNewRoman", part, re.I)
            if font:
                option(
                    font[0],
                    zone + ".font",
                    "Times New Roman"
                    if font[0].lower() == "timesnewroman"
                    else font[0],
                )
            if "TimesNewRoma" in part and "TimesNewRoman" not in part:
                issues.append(f"{source} {loc} 英文字体拼写不完整，核对实际样式")
            sizes = {
                "小二": 18,
                "小三": 15,
                "小四": 12,
                "小五": 9,
                "二号": 22,
                "三号": 16,
                "四号": 14,
                "五号": 10.5,
            }
            for k, size in sizes.items():
                if k in part:
                    option(k, zone + ".size_pt", size)
                    break
            for keyword in ("加粗", "加黑"):
                if re.search(
                    r"(?:不|不得|无需|禁止|不应|取消)(?:使用|采用)?" + keyword, part
                ):
                    emit(zone + ".bold", False, part)
                else:
                    option(keyword, zone + ".bold", True)
            option("居中", zone + ".alignment", "center")
            option("左对齐", zone + ".alignment", "left")
    return facts, notes, issues


def resolve(facts, decisions):
    groups = {}
    active = {}
    conflicts = {}
    for f in facts:
        if f["status"] != "advisory":
            groups.setdefault(f["key"], []).append(f)
    for k, items in groups.items():
        if all(i["value"] == items[0]["value"] for i in items):
            active[k] = items[0]["value"]
        elif (
            k.endswith((".count", ".length")) and len({i["source"] for i in items}) == 1
        ):
            # Merge a split lower/upper bound only within a single unambiguous source.
            spans = {tuple(i["value"]) for i in items}
            lo = {a for a, b in spans if a is not None}
            hi = {b for a, b in spans if b is not None}
            if (
                all(None in span for span in spans)
                and len(lo) == len(hi) == 1
                and min(lo) <= max(hi)
            ):
                active[k] = [min(lo), max(hi)]
            else:
                conflicts[k] = items
        else:
            conflicts[k] = items
    for k, v in decisions.items():
        if not v.get("basis"):
            raise ValueError("人工决定必须注明依据")
        active[k] = v["value"]
        conflicts.pop(k, None)
    return active, conflicts


def parse_all(paths, degree, decisions, degree_type=""):
    facts = []
    notes = []
    layouts = {}
    issues = []
    for sid, p in paths.items():
        f, n, i = extract(p, sid, degree, degree_type)
        facts.extend(f)
        notes.extend(n)
        issues.extend(i)
        if Path(p).suffix.lower() == ".docx":
            layouts[sid] = layout(p)
    valid = {}
    for key, choice in decisions.items():
        if any(
            k not in paths or fingerprint(paths[k]) != digest
            for k, digest in choice.get("source_hashes", {}).items()
        ):
            issues.append(f"{key} 人工依据已变化，暂停旧决定并重新核对")
        else:
            valid[key] = choice
    active, conflicts = resolve(facts, valid)
    for key in decisions.keys() - valid.keys():
        active.pop(key, None)
        conflicts[key] = [f for f in facts if f["key"] == key]
    return dict(
        active=active,
        conflicts=conflicts,
        candidates=facts,
        clauses=notes,
        observed_layout=layouts,
        issues=issues,
        decisions=valid,
    )
