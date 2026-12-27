"""Optional project memory. Validate links and staleness, never certify semantics."""

import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

from citations import doi_key
from materials import clean, lines


def empty():
    return dict(
        goal="",
        questions=[],
        relations=[],
        claims=[],
        searches=[],
        literature=[],
        chapters=[],
        terms=[],
        symbols=[],
        revisions=[],
    )


def require(condition, message):
    if not condition:
        raise ValueError("写作记录：" + message)


def index(rows, label):
    by_id = {row["id"]: row for row in rows}
    require(len(by_id) == len(rows), f"{label}编号重复")
    return by_id


def digest(obj):
    data = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def classify(claim, question, anchors, papers, sig, metrics, work):
    evidence = claim.get("evidence", [])
    refs = claim.get("refs", [])
    key = claim["id"]
    require(
        set(evidence) <= anchors.keys() and set(refs) <= papers.keys(),
        f"{key} 证据或文献编号不存在",
    )
    for eid in evidence:
        require(
            anchors[eid][0] == question["item"], f"{key} 的证据 {eid} 属于另一项研究"
        )
    sources = {anchors[e][1]["source"] for e in evidence}
    sources.update(papers[r]["source"] for r in refs if "source" in papers[r])
    # Only dependencies of this claim participate. An unrelated chapter edit is harmless.
    payload = [
        {k: v for k, v in claim.items() if k not in ("status", "checked")},
        question,
        {k: work[k] for k in ("methods", "conditions", "limits") if k in work},
        [anchors[e] for e in evidence],
        [papers[r] for r in refs],
        {k: sig[k] for k in sources},
    ]
    if claim["kind"] == "观测":
        payload.append(
            [
                metrics["metrics"],
                [m for m in metrics["tables"] if m["source"] in sources],
            ]
        )
    token = digest(payload)
    if claim["status"] == "冲突":
        reason = "原始依据冲突"
    elif claim["kind"] in ("假设", "计划"):
        reason = "尚待验证，不能作为已完成成果"
    elif not evidence and not refs:
        reason = "缺少证据或文献"
    elif any(
        papers[r]["level"] == "题录"
        or not papers[r].get("location")
        or not papers[r].get("finding")
        for r in refs
    ):
        reason = "文献缺少可支持论点的阅读记录"
    elif not claim["sections"]:
        reason = "未说明使用位置"
    elif claim["status"] != "已核":
        reason = "等待核对原文"
    elif claim.get("checked") != token:
        reason = "未绑定核对版本，或论点与依据已变化"
    else:
        reason = ""
    return dict(id=key, reason=reason, review_token=token, sections=claim["sections"])


def inspect(cfg, signatures, manuscript):
    w = cfg.get("writing", {})
    works = cfg["research"]["items"]
    indexed_works = {i["id"]: i for i in works}
    ids = indexed_works.keys()
    anchors = {}
    for item in works:
        for a in item.get("evidence", []):
            if "id" in a:
                require(a["id"] not in anchors, "证据 ID 重复 " + a["id"])
                anchors[a["id"]] = (item["id"], a)
    q = index(w.get("questions", []), "问题")
    claims = index(w.get("claims", []), "论点")
    papers = index(w.get("literature", []), "文献")
    searches = index(w.get("searches", []), "检索")
    revisions = index(w.get("revisions", []), "意见")
    warnings = []
    for k, question in q.items():
        require(question["item"] in ids, f"{k} 的研究不存在")
        if not any(c["question"] == k for c in claims.values()):
            warnings.append(f"{k} 尚未关联论点")
    for r in w.get("relations", []):
        require(
            {r["left"], r["right"]} <= ids and r["left"] != r["right"],
            "章节关系需要两项不同的已有研究",
        )
    for ch in w.get("chapters", []):
        require("question" not in ch or ch["question"] in q, "章节关联的问题不存在")
    seen = {}
    for k, paper in papers.items():
        require(set(paper.get("questions", [])) <= q.keys(), f"{k} 关联的问题不存在")
        require("via" not in paper or paper["via"] in searches, f"{k} 的检索记录不存在")
        if "source" in paper:
            source = cfg["project"]["sources"].get(paper["source"], {})
            require(source.get("kind") == "study", f"{k} 的本地文献来源无效")
        for field, value in (
            ("DOI", doi_key(paper.get("doi", "") or paper.get("url", ""))),
            ("题名", clean(paper["title"]).casefold()),
        ):
            if value and (field, value) in seen:
                warnings.append(f"{k} 与 {seen[field, value]} 的{field}相同，复核版本")
            seen[field, value] = k
    checks = []
    for k, claim in claims.items():
        require(claim["question"] in q, f"{k} 的问题不存在")
        checks.append(
            classify(
                claim,
                q[claim["question"]],
                anchors,
                papers,
                signatures,
                cfg["metrics"],
                indexed_works[q[claim["question"]]["item"]],
            )
        )
    for k, r in revisions.items():
        require(set(r.get("claims", [])) <= claims.keys(), f"{k} 的论点不存在")
        if r["status"] == "已核验":
            require(r.get("proof"), f"{k} 已核验需给出回读位置或依据")
            if any(c["reason"] and c["id"] in r.get("claims", []) for c in checks):
                warnings.append(f"{k} 关联论点有待核项，重新核对修改说明")
    meanings = defaultdict(set)
    for record in w.get("symbols", []) + w.get("terms", []):
        require(set(record.get("items", [])) <= ids, "术语或符号的研究范围不存在")
        if "symbol" in record:
            meanings[record["scope"], record["symbol"]].add(record["meaning"])
    for (scope, symbol), names in meanings.items():
        if len(names) > 1:
            warnings.append(f"{scope} 的 {symbol} 有多种定义")
    hits = []
    terms = [t for t in w.get("terms", []) if t.get("avoid")]
    if manuscript and terms:
        for loc, line in lines(manuscript):
            for term in terms:
                for alias in term["avoid"]:
                    if alias in line:
                        hits.append(
                            dict(at=loc, alias=alias, preferred=term["preferred"])
                        )
    return dict(checks=checks, warnings=warnings, term_hits=hits)


def section_key(label):
    """Use an explicit number, or the exact normalized title for unnumbered sections."""
    label = unicodedata.normalize("NFKC", label).strip()
    number = re.match(r"^(?:第\s*)?(\d+(?:\.\d+)*)(?=\s|[章节、:]|$)", label)
    if number:
        return number[1]
    chapter = re.match(
        r"^第([一二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九])章",
        label,
    )
    if chapter:
        digits = "零一二三四五六七八九"
        tens, sep, ones = chapter[1].partition("十")
        if sep:
            return str(10 * digits.index(tens or "一") + digits.index(ones or "零"))
        return str(digits.index(tens))
    return label


class Section:
    """Resolve only explicit question, claim and chapter links. Never infer from order."""

    def __init__(self, w, label, item):
        self.key = section_key(label)
        require(self.key, "章节不能为空")
        linked = {
            r["question"]
            for r in w.get("chapters", [])
            if r.get("question") and self.matches(r["section"])
        }
        linked.update(
            c["question"]
            for c in w.get("claims", [])
            if any(map(self.matches, c["sections"]))
        )
        questions = [
            q
            for q in w.get("questions", [])
            if q["id"] in linked or any(map(self.matches, q.get("sections", [])))
        ]
        owners = {q["item"] for q in questions}
        require(
            owners, "章节未关联研究。请核对章节，或去掉 --section，按 --item ID 取材"
        )
        require(not item or item in owners, "章节与指定研究不匹配")
        require(
            item or len(owners) == 1,
            "章节关联多项研究，请分别指定 --item ID 或使用完整上下文",
        )
        self.item = item or next(iter(owners))
        self.questions = {q["id"] for q in questions if q["item"] == self.item}

    def matches(self, label):
        candidate = section_key(label)
        return candidate == self.key or (
            self.key[0].isdigit() and candidate.startswith(self.key + ".")
        )

    def covers_symbol(self, scope):
        # Free text can name multiple chapters. Filter only unambiguous numeric scopes.
        if not re.fullmatch(r"第?[一二三四五六七八九十\d.]+[章节]?", scope.strip()):
            return True
        key = section_key(scope)
        return (
            not re.fullmatch(r"\d+(?:\.\d+)*", self.key)
            or not re.fullmatch(r"\d+(?:\.\d+)*", key)
            or self.matches(key)
            or self.key.startswith(key + ".")
        )


def vocabulary(w, item, focus=None):
    return {
        k: [
            t
            for t in w.get(k, [])
            if (not item or not t.get("items") or item in t["items"])
            and (not focus or k != "symbols" or focus.covers_symbol(t["scope"]))
        ]
        for k in ("terms", "symbols")
    }


def select(w, audit, task, item, focus=None):
    """Scope writing context. Keep proposed claims and review notes out of normal drafts."""
    view = {}
    q = [
        row
        for row in w.get("questions", [])
        if (not item or row["item"] == item)
        and (not focus or row["id"] in focus.questions)
    ]
    qids = {row["id"] for row in q}
    claims = [
        c
        for c in w.get("claims", [])
        if c["question"] in qids
        and (not focus or not c["sections"] or any(map(focus.matches, c["sections"])))
    ]
    ids = {c["id"] for c in claims}
    checks = [c for c in audit["checks"] if c["id"] in ids]
    usable = {c["id"] for c in checks if not c["reason"]}
    if task not in ("citations", "literature"):
        view.update(goal=w.get("goal", ""), questions=q)
        view["relations"] = [
            r
            for r in w.get("relations", [])
            if not item or item in (r["left"], r["right"])
        ]
        view["chapters"] = [
            ch
            for ch in w.get("chapters", [])
            if (not item or ch.get("question") in qids)
            and (not focus or focus.matches(ch["section"]))
        ]
        view.update(vocabulary(w, item, focus))
        view["checked_claims"] = [
            {k: v for k, v in c.items() if k != "checked"}
            for c in claims
            if c["id"] in usable
        ]
        view["pending"] = [
            dict(id=c["id"], reason=c["reason"], sections=c["sections"])
            for c in checks
            if c["reason"]
        ]
    if task in ("consistency", "revision", "review", "argument"):
        view["needs_review"] = [c for c in claims if c["id"] not in usable]
        view["verification"] = checks
        view["warnings"] = audit["warnings"]
        view["term_hits"] = audit["term_hits"][:30]
        view["term_hit_count"] = len(audit["term_hits"])
    if task == "revision":
        view["revisions"] = [
            r
            for r in w.get("revisions", [])
            if not item or ids.intersection(r.get("claims", []))
        ]
    if task in ("literature", "citations"):
        view["questions"] = q
        view["citation_links"] = [
            dict(
                id=c["id"],
                sections=c["sections"],
                text=c["text"],
                refs=c["refs"],
                checked=c["id"] in usable,
            )
            for c in claims
            if c.get("refs") and c["kind"] not in ("计划", "假设")
        ]
    broad = task in (
        "literature",
        "citations",
        "introduction",
        "consistency",
        "review",
        "revision",
        "argument",
    )
    cited = {r for c in claims if broad or c["id"] in usable for r in c.get("refs", [])}
    view["literature"] = [
        p
        for p in w.get("literature", [])
        if p["id"] in cited
        or (broad and (not item or qids.intersection(p.get("questions", []))))
    ]
    if task == "literature":
        search_ids = {p.get("via") for p in view["literature"]}
        view["searches"] = [
            s for s in w.get("searches", []) if not item or s["id"] in search_ids
        ]
    return view


def feedback(path):
    """Read standard Word comment anchors and revision counts without changing the package."""
    if not path or Path(path).suffix.lower() != ".docx":
        return {"status": "没有 DOCX 主稿，按用户提供的评阅意见核对"}
    from lxml import etree as ET

    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    parser = ET.XMLParser(resolve_entities=False, no_network=True)
    with ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"), parser)
        anchors = {}
        for n, p in enumerate(root.find(ns + "body").findall(ns + "p"), 1):
            for tag in ("commentRangeStart", "commentReference"):
                for node in p.iter(ns + tag):
                    anchors.setdefault(node.get(ns + "id"), f"P{n}")
        comments = []
        if "word/comments.xml" in z.namelist():
            notes = ET.fromstring(z.read("word/comments.xml"), parser)
            for node in notes.iter(ns + "comment"):
                k = node.get(ns + "id")
                comments.append(
                    dict(
                        id=k,
                        at=anchors.get(k, "需在原文定位"),
                        request="".join(x.text or "" for x in node.iter(ns + "t")),
                    )
                )
    return dict(
        comments=comments,
        changes={
            k: len(list(root.iter(ns + k)))
            for k in ("ins", "del", "moveFrom", "moveTo")
        },
    )
