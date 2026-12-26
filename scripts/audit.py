"""Scope counts to body paragraphs. Rule evidence comes exclusively from the active project."""

import re
from pathlib import Path

from docx import Document
from materials import clean, describe, lines


def han(s):
    return len(re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff]", s))


def limits(v, span):
    if v is None:
        return "未定位"
    if not span:
        return "无适用规则"
    lo, hi = span
    return (
        "超出范围"
        if (lo is not None and v < lo) or (hi is not None and v > hi)
        else "范围内"
    )


def inspect(path, rules, profile):
    data = []
    if Path(path).suffix.lower() == ".docx":
        for i, p in enumerate(Document(path).paragraphs, 1):
            if p.text.strip() and not re.match(r"(?i)^(toc|目录)", p.style.name):
                data.append((f"P{i}", p.text.strip(), p))
    else:
        data = [(loc, re.sub(r"^#+\s*", "", s), None) for loc, s in lines(path)]
    abstract = []
    body = []
    refs = []
    thanks = []
    words = []
    chapters = []
    mismatches = []
    unverified = set()
    zone = ""
    start = profile.get("body_start")
    capture = {
        "abstract.zh": abstract,
        "body": body,
        "references": refs,
        "acknowledgements": thanks,
    }
    for loc, t, p in data:
        k = clean(t)
        if k in ("摘要", "中文摘要"):
            zone = "abstract.zh"
            continue
        if k in ("目录", "ABSTRACT", "英文摘要") or k.startswith(
            ("论文类型:", "KEYWORDS:", "TYPEOFTHESIS:")
        ):
            zone = ""
            continue
        if zone == "abstract.zh" and k.startswith(("关键词", "关键字")):
            words = [
                x for x in re.split("[;、,]", re.sub(r"^(关键词|关键字):?", "", k)) if x
            ]
            zone = ""
            continue
        if k == "参考文献":
            zone = "references"
            continue
        if k == "致谢":
            zone = "acknowledgements"
            continue
        if re.fullmatch(r"附录[A-Z一二三]?|攻读.*学位期间.*成果|声明", k):
            zone = ""
            continue
        if (start and k == clean(start)) or (
            not start
            and re.fullmatch(
                r"(?:第[一1]章|1[.、]?)?(?:绪论|引言|绪言|概述|绪言与背景)", k
            )
        ):
            zone = "body"
        if zone not in capture:
            continue
        scope = zone
        if zone == "body":
            h = (
                re.match(r"(?i)(?:heading|标题)\s*(\d+)$", p.style.name)
                if p is not None
                else None
            )
            if h:
                scope = "heading." + h[1]
            if (
                not chapters
                or scope == "heading.1"
                or re.match(
                    r"^(第[一二三四五六七八九十0-9]+章|[1-9]\d?\s+[^\d.])[^。]{0,48}$",
                    t,
                )
            ):
                chapters.append({"heading": t, "han": 0})
            chapters[-1]["han"] += han(t)
        capture[zone].append(t)
        if p is not None and scope in [
            "abstract.zh",
            "body",
            "heading.1",
            "heading.2",
            "heading.3",
        ]:
            observed = describe(p)
            for field, prop in [
                ("font", "eastAsia"),
                ("size_pt", "size_pt"),
                ("line_spacing", "line_spacing"),
                ("indent_chars", "firstLineChars"),
                ("bold", "b"),
                ("alignment", "jc"),
                ("grid", "snapToGrid"),
            ]:
                key = scope + "." + field
                if key not in rules:
                    continue
                if prop not in observed:
                    unverified.add(key)
                elif observed[prop] != rules[key]:
                    mismatches.append(
                        {
                            "at": loc,
                            "field": key,
                            "expected": rules[key],
                            "observed": observed[prop],
                        }
                    )
    counts = {
        "abstract.zh.length": han("".join(abstract)) if abstract else None,
        "keywords.count": len(words) if words else None,
        "body.length": han("".join(body)) if body else None,
        "acknowledgements.length": han("".join(thanks)) if thanks else None,
    }
    cited = set()
    listed = []
    full = "\n".join(body)
    for seg in re.findall(r"[\[［]([\d,，、\s–—-]+)[\]］]", full):
        for x in re.split("[,，、]", seg):
            m = re.fullmatch(r"(\d+)(?:[–—-](\d+))?", clean(x))
            if m:
                a = int(m[1])
                b = int(m[2] or a)
                if 0 <= b - a <= 500:
                    cited.update(range(a, b + 1))
    for s in refs:
        m = re.match(r"^\[(\d+)\]", clean(s))
        if m:
            listed.append(int(m[1]))
    counts["references.count"] = len(listed) or None
    citations = {"status": "未识别完整的显式编号，需人工核对"}
    if listed and body:
        citations = {
            "missing": sorted(cited - set(listed)),
            "unused": sorted(set(listed) - cited),
            "duplicate": sorted({n for n in listed if listed.count(n) > 1}),
        }
    goal = profile.get("target_han")
    return {
        "unit": "中文汉字估算，正文含标题，不含表格、公式对象和前后置部分",
        "counts": {
            k: {"value": v, "rule": rules.get(k), "result": limits(v, rules.get(k))}
            for k, v in counts.items()
        },
        "chapters": chapters,
        "keywords": words,
        "citations": citations,
        "format_differences": mismatches,
        "properties_not_resolved": sorted(unverified),
        "target_han": goal,
        "remaining_han": goal - counts["body.length"]
        if goal and counts["body.length"] is not None
        else None,
    }
