"""Local idea notebook. Only an explicitly requested research session may perform searches."""

import hashlib
import json
import re
from datetime import date
from html import escape
from urllib.parse import urlencode, urlsplit

from materials import clean, fingerprint

SCHOLAR = "Google Scholar"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def baseline(cfg, paths, item):
    project = cfg["project"]
    works = [w for w in cfg["research"]["items"] if not item or w["id"] == item]
    check(not item or works, "没有该研究 ID")
    if item:
        ids = works[0]["sources"]
    else:
        ids = [k for k, v in project["sources"].items() if v["kind"] == "study"]
    raw = [project["title"], works, {k: fingerprint(paths[k]) for k in ids}]
    return hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()


def plan(args, cfg, paths):
    mode = args.mode or "prefer"
    sites = args.site or ([SCHOLAR] if mode == "prefer" else [])
    return dict(
        status="proposal",
        item=args.item,
        baseline=baseline(cfg, paths, args.item),
        search=dict(mode=mode, sites=sites, queries=args.query or [], log=[]),
        known="",
        gap="",
        sources=[],
        candidates=[],
        decision=None,
    )


def by_id(rows):
    index = {x["id"]: x for x in rows}
    check(len(index) == len(rows), "同一列表内编号重复")
    return index


def verify(d):
    s = d["search"]
    logs = by_id(s["log"])
    papers = by_id(d["sources"])
    candidates = by_id(d["candidates"])
    if s["mode"] == "offline":
        check(
            not (s["sites"] or s["queries"] or logs or papers),
            "离线模式只使用本地材料，不接受检索记录或外部文献",
        )
    else:
        check(s["sites"], "请指定检索站点")
    for event in logs.values():
        check(
            date.fromisoformat(event["date"]).isoformat() == event["date"],
            "请使用 YYYY-MM-DD 格式",
        )
        if s["mode"] == "only":
            check(event["site"] in s["sites"], "检索记录超出指定站点")
    titles, urls = set(), set()
    for p in papers.values():
        check(
            logs.get(p["via"], {}).get("status") == "found",
            "文献需要关联有效的命中记录",
        )
        url = p["url"]
        link = urlsplit(url)
        check(
            link.scheme == "https"
            and link.hostname
            and not link.username
            and not re.search(r'[\s<>\\"]', url),
            "请使用可核对的 HTTPS 论文链接",
        )
        title = clean(p["title"]).casefold()
        key = link._replace(fragment="").geturl().rstrip("/")
        check(
            title not in titles and key not in urls,
            "文献重复，请按题名、DOI 和版本合并",
        )
        titles.add(title)
        urls.add(key)
    for idea in candidates.values():
        check(set(idea["refs"]) <= papers.keys(), "候选方案引用未知文献")
    seen = set()
    for row in d.get("comparisons", []):
        key = (row["candidate"], row["paper"])
        check(key not in seen, "同一候选与文献请合并记录")
        seen.add(key)
        check(
            key[0] in candidates and key[1] in candidates[key[0]]["refs"],
            "近邻比较必须指向候选已引用的文献",
        )
        if "check" in row:
            event = logs.get(row["check"], {})
            check(
                event.get("stage") == "check" and event.get("status") == "found",
                "近邻复查须指向第二轮有效命中",
            )
    a = d["decision"]
    if candidates or a:
        check(d["known"].strip() and d["gap"].strip(), "先说明已有证据与待核实问题")
    if a:
        selected = set(a["selected"])
        check(selected <= candidates.keys(), "所选方案不存在")
        if a["route"] == "combine":
            check(len(selected) >= 2, "融合需要至少两项不同思路")
        elif a["route"] == "single":
            check(len(selected) == 1, "单选保留一项")
        else:
            check(not selected, "暂缓或补证时无需选择新方案")


def plain(value):
    return re.sub(
        r"([\\\[\]*`_])", r"\\\1", escape(" ".join(value.split()), quote=False)
    )


def render(d, cfg, paths):
    check(
        d["baseline"] == baseline(cfg, paths, d["item"]),
        "研究基础变化，请重核设想并归档旧笔记后重新初始化",
    )
    verify(d)
    s = d["search"]
    a = d["decision"]
    scope = d["item"] or "当前项目"
    modes = {"prefer": "优先查询", "only": "仅限指定站点", "offline": "仅用本地材料"}
    lines = [
        "# 研究拓展评估",
        "",
        "> 研究设想，尚未验证。检索记录由助手整理，程序仅核对结构与关联。不能据此认定首创或写成已获成果。",
        "",
        f"研究范围为 {plain(scope)}。{modes[s['mode']]}"
        + (" · " + "、".join(map(plain, s["sites"])) if s["sites"] else ""),
        "",
        "## 研究起点",
        "",
        plain(d["known"]) or "待核对现有成果。",
        "",
        plain(d["gap"]) or "待诊断实际缺口。",
        "",
    ]
    if a:
        lines[6:6] = ["**优先验证**　" + plain(a["pilot"]), ""]
    if d["candidates"]:
        lines.extend(["## 候选思路", ""])
    for c in d["candidates"]:
        refs = "、".join(c["refs"]) or "仅据本地材料提出，缺少外部文献支撑"
        lines.extend(
            [
                f"### {c['id']}　{plain(c['name'])}",
                "",
                plain(c["problem"]),
                "",
                plain(c["mechanism"]),
                "",
            ]
        )
        for label, key in [
            ("研究价值", "value"),
            ("证据可信程度", "confidence"),
            ("所需资源", "cost"),
            ("主要风险", "risk"),
            ("如何初验", "test"),
        ]:
            if key in c:
                lines.append(f"- **{label}**　{plain(c[key])}")
        lines.extend([f"- **相关依据**　{refs}", ""])
    papers = by_id(d["sources"])
    if d.get("comparisons"):
        lines.extend(["## 最接近的工作与待核实差异", ""])
    for row in d.get("comparisons", []):
        level = papers[row["paper"]]["level"]
        lines.extend([f"### {row['candidate']} 与 {row['paper']}", ""])
        for key, label in [
            ("problem", "问题"),
            ("signal", "信号来源"),
            ("mechanism", "具体操作"),
            ("target", "作用对象"),
            ("scope", "适用前提"),
            ("evidence", "原文位置"),
            ("difference", "候选差异"),
            ("uncertainty", "尚待核实"),
        ]:
            lines.append(f"- {label}　{plain(row[key])}")
        if row.get("check"):
            lines.append("- 复查记录　" + row["check"])
        if level != "full":
            lines.append("- 未读全文，仅能初筛相似性，不能排除技术重合。")
        lines.append("")
    if a:
        route = {
            "combine": "融合验证",
            "single": "单项验证",
            "strengthen": "先补证据",
            "defer": "暂缓拓展",
        }[a["route"]]
        lines.extend(["## 建议路径　" + route + "　" + " + ".join(a["selected"]), ""])
        for label, key in [
            ("取舍理由", "rationale"),
            ("待检验假设", "hypothesis"),
            ("已有工作与重合风险", "overlap"),
            ("对照设计", "controls"),
            ("停止或退回条件", "stop"),
            ("章节安排", "fit"),
            ("拟议过渡段", "bridge"),
        ]:
            lines.extend([f"**{label}**", "", plain(a[key]), ""])
    lines.extend(["## 文献与适用边界", ""])
    if not d["sources"]:
        lines.extend(["未录入可核对的外部文献。", ""])
    for p in d["sources"]:
        level = {"full": "全文", "excerpt": "原文片段", "abstract": "摘要"}[p["level"]]
        lines.extend(
            [
                f"**{p['id']}**　[{plain(p['title'])}](<{p['url']}>)",
                "",
                f"{plain(p['credit'])} · {level} · {plain(p['location'])} · {p['via']}",
                "",
                plain(p["finding"]) + " " + plain(p["limit"]),
                "",
            ]
        )
    lines.extend(["## 检索记录", ""])
    if not any(e["stage"] == "check" and e["status"] == "found" for e in s["log"]):
        lines.extend(["尚无可供比较的组合检索结果，不能据此判断新颖性。", ""])
    if s["queries"]:
        lines.extend(["计划检索词，下列链接不会自动发起查询。", ""])
        for q in s["queries"]:
            if SCHOLAR in s["sites"]:
                url = "https://scholar.google.com/scholar?" + urlencode(
                    {"q": q, "hl": "zh-CN"}
                )
                lines.append(f"- [{plain(q)}](<{url}>)")
            else:
                lines.append("- " + plain(q))
        lines.append("")
    if not s["log"]:
        lines.append("未记录在线检索。")
    for e in s["log"]:
        stage = "组合复查" if e["stage"] == "check" else "方向检索"
        state = {"found": "有命中", "blocked": "无法访问", "empty": "未找到相关结果"}[
            e["status"]
        ]
        lines.extend(
            [
                f"- {e['id']} · {e['date']} · {stage} · {plain(e['site'])} · {state}  ",
                "  " + plain(e["query"]) + "  ",
                "  " + plain(e["note"]),
            ]
        )
    return "\n".join(lines) + "\n"
