"""Local engineering thesis CLI. All project I/O is anchored at an explicit project root."""

import argparse
import json
import os
import re
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

import innovation
import writing
import yaml
from audit import inspect
from evidence import best, calculate, distributions, tabulate
from jsonschema import Draft202012Validator
from materials import fingerprint, index_file, lines
from rules import parse_all

HOME = Path(__file__).resolve().parents[1]
DOMAINS = {
    "algorithm": "算法与验证",
    "software-system": "系统需求、设计与测试",
    "engineering-design": "工程设计与约束验证",
    "modeling-simulation": "建模、仿真与验证",
    "experimental-research": "实验设计与分析",
}
FILES = ("project", "decisions", "research", "metrics", "progress")
TOPICS = {
    "abstract": ("abstract", "keywords"),
    "outline": ("body", "heading", "pages"),
    "methods": ("body", "figures", "tables", "heading"),
    "results": ("tables", "figures", "body"),
    "citations": ("references",),
    "format": ("",),
    "review": ("",),
    "defense": ("body",),
    "ideas": ("body",),
    "argument": ("body", "heading"),
    "chapter": ("body", "heading", "figures", "tables"),
    "introduction": ("body", "references"),
    "literature": ("body", "references"),
    "conclusion": ("body",),
    "polish": ("body", "abstract"),
    "consistency": ("",),
    "revision": ("",),
}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def dump(data):
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=110)


def read(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def save(path, text):
    require(not path.is_symlink(), "拒绝写入符号链接")
    with tempfile.NamedTemporaryFile(
        dir=path.parent, mode="w", encoding="utf-8", delete=False
    ) as f:
        f.write(text)
    os.replace(f.name, path)


def validate(name, data):
    schema = json.loads((HOME / "schemas" / f"{name}.schema.json").read_text())
    errors = list(Draft202012Validator(schema).iter_errors(data))
    if errors:
        e = errors[0]
        raise ValueError(f"{name}.yaml {list(e.path)} 配置不符合约束 {e.validator}")


def init(base, args):
    require(not base.exists(), "项目已初始化，请使用 scan 或编辑现有配置")

    def rel(p):
        p = Path(p).expanduser().resolve(strict=True)
        require(p.is_file(), "资料必须是文件")
        return os.path.relpath(p, base.parent)

    sources = {}
    for prefix, kind, paths in [
        ("R", "rule", args.template),
        ("S", "study", args.source),
    ]:
        for i, path in enumerate(paths, 1):
            sources[f"{prefix}{i}"] = {"kind": kind, "path": rel(path)}
    config = dict(
        version=1,
        title=args.title,
        school=args.school,
        degree=args.degree,
        discipline=args.discipline,
        degree_type=args.degree_type,
        domains=list(dict.fromkeys(args.domain)),
        target_han=args.goal,
        manuscript=rel(args.manuscript) if args.manuscript else None,
        sources=sources,
        preferences={
            "language": "zh-CN",
            "review_first": True,
            "preserve_styles": True,
        },
    )
    files = dict(
        project=config,
        decisions={},
        research={"items": [], "warnings": []},
        metrics={"metrics": [], "tables": []},
        progress={"sections": [], "outline": [], "notes": []},
    )
    for name, x in files.items():
        validate(name, x)
    base.mkdir(parents=True, mode=0o700)
    save(base / ".gitignore", "*\n")
    for name, x in files.items():
        save(base / (name + ".yaml"), dump(x))


def load(base):
    require(base.is_dir() and not base.is_symlink(), "请先初始化独立项目")
    cfg = {}
    optional = base / "writing.yaml"
    require(not optional.is_symlink(), "拒绝读取链接 writing.yaml")
    for name in FILES + (("writing",) if optional.exists() else ()):
        p = base / (name + ".yaml")
        require(p.is_file() and not p.is_symlink(), f"缺少有效的 {name}.yaml")
        x = read(p)
        validate(name, x)
        cfg[name] = x
    proj = cfg["project"]
    sources = proj["sources"]
    paths = {
        sid: (base.parent / d["path"]).resolve(strict=True)
        for sid, d in sources.items()
    }
    require(len(set(paths.values())) == len(paths), "重复引用同一文件，请去重")
    identifiers = set()
    for item in cfg["research"]["items"]:
        require(item["id"] not in identifiers, "研究 ID 重复")
        identifiers.add(item["id"])
        for sid in item["sources"]:
            require(
                sid in sources and sources[sid]["kind"] == "study",
                f"研究引用未知的资料 {sid}",
            )
        for ev in item.get("evidence", []):
            require(ev["source"] in item["sources"], "证据来源与本项研究不匹配")
    for spec in cfg["metrics"]["tables"]:
        require(
            spec["source"] in sources and sources[spec["source"]]["kind"] == "study",
            "数据来源不属于本项目的研究材料",
        )
    for k, v in cfg["decisions"].items():
        if k.endswith((".count", ".length")):
            span = v["value"]
            require(
                isinstance(span, list)
                and len(span) == 2
                and all(x is None or type(x) is int and x >= 0 for x in span)
                and (None in span or span[0] <= span[1]),
                "范围应为 [下限, 上限]",
            )
    return cfg, paths


def signatures(base, cfg, paths):
    sig = {name: fingerprint(base / (name + ".yaml")) for name in FILES}
    optional = base / "writing.yaml"
    require(not optional.is_symlink(), "拒绝读取链接 writing.yaml")
    if optional.exists():
        sig["writing"] = fingerprint(optional)
    sig.update({sid: fingerprint(p) for sid, p in paths.items()})
    sig["engine"] = {
        p.name: fingerprint(p) for p in sorted((HOME / "scripts").glob("*.py"))
    }

    sig["schemas"] = {
        p.name: fingerprint(p) for p in sorted((HOME / "schemas").glob("*.json"))
    }
    m = cfg["project"]["manuscript"]
    if m:
        sig["manuscript"] = fingerprint(base.parent / m)
    return sig


def plan(cfg, audit=None):
    """Use an existing plan first. Weights are provisional, not school requirements."""
    if cfg["progress"]["outline"]:
        return cfg["progress"]["outline"]
    chapters = (audit or {}).get("chapters", [])
    if len(chapters) > 1:
        return [dict(heading=c["heading"], han=None, status="原稿") for c in chapters]
    items = cfg["research"]["items"]
    if not items:
        return []
    questions = cfg.get("writing", {}).get("questions", [])
    tables = cfg["metrics"]["tables"]
    labels = [("绪论", 2), ("理论基础与相关工作", 2)]
    for x in items:
        technical = min(3, len(x["methods"])) + 1
        validation = min(2, len(x.get("conditions", [])))
        mapped = any(
            t.get("item") == x["id"]
            or (not t.get("item") and t["source"] in x["sources"])
            for t in tables
        )
        validation += int(mapped)
        name = x["title"]
        system = x["type"] == "software-system"
        if len(items) == 1 and validation and x["methods"]:
            labels.append(
                (name + ("的需求与架构" if system else "的设计与方法"), technical)
            )
            labels.append(
                (name + ("的实现与测试" if system else "的验证与分析"), 1 + validation)
            )
        else:
            labels.append(
                (name + ("的系统设计与验证" if system else ""), technical + validation)
            )
    labels.append(("总结与展望", 1))
    total = cfg["project"]["target_han"]
    if len(items) == 1 and not (items[0]["methods"] and (validation or questions)):
        total = None  # Insufficient detail for a reliable single-work budget.
    weights = sum(w for _, w in labels)
    counts = [round(total * w / weights) if total else None for _, w in labels]
    if total:
        largest = max(range(len(labels)), key=lambda i: labels[i][1])
        counts[largest] += total - sum(counts)
    return [dict(heading=s, han=v, status="建议") for (s, _), v in zip(labels, counts)]


def scan(base, cfg, paths, accept=False):
    out = base / "generated"
    require(not out.is_symlink(), "拒绝写入重定向目录")
    out.mkdir(exist_ok=True)
    prev = out / "snapshot.yaml"
    before = read(prev) if prev.is_file() else {}
    sig = signatures(base, cfg, paths)
    profile = cfg["project"]
    template = {
        k: p for k, p in paths.items() if profile["sources"][k]["kind"] == "rule"
    }
    # Legacy decisions have no per-file binding. Keep the original rule fingerprints
    # until the decision is reviewed, including across repeated scans after acceptance.
    rule_versions = {k: sig[k] for k in template}
    old_rules = {
        k: v for k, v in before.get("sources", {}).items() if k.startswith("R")
    }
    origins = {}
    pending = set()
    for key, decision in cfg["decisions"].items():
        if "source_hashes" in decision:
            continue
        prior = before.get("decision_origins", {}).get(key)
        if prior and prior["value"] == decision:
            origins[key] = prior
        else:
            unchanged = (
                before.get("signatures", {}).get("decisions") == sig["decisions"]
            )
            origins[key] = dict(
                value=decision, versions=old_rules if unchanged else rule_versions
            )
        if origins[key]["versions"] != rule_versions:
            pending.add(key)
    result = parse_all(
        template, profile["degree"], cfg["decisions"], profile["degree_type"]
    )
    for key in sorted(pending):
        result["decisions"].pop(key, None)
        result["active"].pop(key, None)
        result["conflicts"][key] = [c for c in result["candidates"] if c["key"] == key]
        result["issues"].append(
            f"{key} 规范来源变化，旧决定暂停，核对后更新依据与 source_hashes"
        )
    validate("school-rules", result)
    index = {
        sid: index_file(p, profile["sources"][sid]["kind"]) for sid, p in paths.items()
    }
    changes = [
        k
        for k in set(before.get("sources", {})) | set(paths)
        if before.get("sources", {}).get(k) != sig.get(k)
    ]
    old = before.get("rules", {})
    diff = {
        k: {"before": old.get(k), "after": result["active"].get(k)}
        for k in set(old) | set(result["active"])
        if old.get(k) != result["active"].get(k)
    }
    if before and changes:
        save(
            out / "pending-changes.yaml",
            dump(
                {
                    "sources": sorted(changes),
                    "changes": diff,
                    "new_conflicts": result["conflicts"],
                    "issues": result["issues"],
                }
            ),
        )
        require(
            accept,
            "来源已变化，已生成 pending-changes.yaml。核查模板、证据、人工决定和数据列后，用 scan --accept-changes 接受。",
        )
    for item in cfg["research"]["items"]:
        for anchor in item.get("evidence", []):
            sid = anchor["source"]
            loc = anchor["at"]
            require(
                any(
                    (k == loc or k.startswith(loc + ":"))
                    and anchor["quote"].casefold() in s.casefold()
                    for k, s in lines(
                        paths[sid],
                        int(re.match("p([0-9]+)", loc)[1])
                        if re.match("p([0-9]+)", loc)
                        else None,
                    )
                ),
                f"{sid} {loc} 未找到证据短句，请复核",
            )
    works = cfg["research"]["items"]
    rows = calculate(paths, cfg["metrics"], works)
    shared = {s for s in paths if sum(s in x["sources"] for x in works) > 1}
    unassigned = [r for r in rows if r["source"] in shared and not r["item"]]
    usable = [r for r in rows if r["source"] not in shared or r["item"]]
    audit = (
        inspect(base.parent / profile["manuscript"], result["active"], profile)
        if profile["manuscript"]
        else {}
    )
    manuscript = base.parent / profile["manuscript"] if profile["manuscript"] else None
    checks = writing.inspect(cfg, sig, manuscript)
    outline = plan(cfg, audit)
    warnings = list(result["issues"]) + cfg["research"]["warnings"]
    if unassigned:
        warnings.append(
            f"共享来源有 {len(unassigned)} 项归属不明，已排除出写作统计。"
            "请在 metrics.yaml 指定 item 或 columns.item，详见 comparisons.tsv。"
        )
    if any(not c.get("source_hashes") for c in cfg["decisions"].values()):
        warnings.append("存在未绑定来源版本的人工决定，请对照当前原文复核。")
    for key, data in index.items():
        if data["kind"] == "rule":
            cover = " ".join(data["sample"])
            if ("专业学位" in cover and "学术" in profile["degree_type"]) or (
                "学术学位" in cover and "专业" in profile["degree_type"]
            ):
                warnings.append(
                    key
                    + " 示例封面学位类别与个人项目不符，保留本人封面，分学位条款需复核"
                )
        if data["empty_pages"]:
            warnings.append(key + " 空白或扫描页 " + ", ".join(data["empty_pages"]))
    if not template:
        warnings.append("尚未提供学校规范。未默认添加学校规则。")
    if not cfg["research"]["items"]:
        warnings.append("研究条目尚未整理。材料数量不代表贡献数量。")
    if result["conflicts"]:
        warnings.append("存在未决冲突，对应字段已暂停用于检查。")
    if profile["target_han"] and "body.length" in result["active"]:
        from audit import limits

        if limits(profile["target_han"], result["active"]["body.length"]) == "超出范围":
            warnings.append("个人目标与正文长度规则可能冲突，先核实统计口径")
    stats = {
        "rules": len(result["active"]),
        "conflicts": len(result["conflicts"]),
        "sources": len(index),
        "research_items": len(cfg["research"]["items"]),
        "observations": len(rows),
        "checked_deltas": sum(r["reported_checked"] for r in rows),
    }
    highlights = best(usable)
    summary = {
        "counts": stats,
        "warnings": warnings,
        "best": highlights,
        "distributions": distributions(usable),
        "unassigned_count": len(unassigned),
        "non_improvements": [r for r in usable if Decimal(r["improvement"]) <= 0],
        "outline": outline,
    }
    require(sig == signatures(base, cfg, paths), "扫描期间源文件发生修改，请重试")
    snapshot = {
        "signatures": sig,
        "sources": {k: sig[k] for k in paths},
        "rules": result["active"],
        "decision_origins": origins,
    }
    outputs = {
        "index.yaml": index,
        "school-rules.yaml": result,
        "audit.yaml": audit,
        "summary.yaml": summary,
        "consistency.yaml": checks,
    }
    for name, val in outputs.items():
        save(out / name, dump(val))
    save(out / "comparisons.tsv", tabulate(rows))
    save(out / "report.md", report(profile, summary, result, audit, index, checks))
    if before and changes:
        save(
            out / "last-changes.yaml", dump({"sources": sorted(changes), "rules": diff})
        )
    (out / "pending-changes.yaml").unlink(missing_ok=True)
    save(prev, dump(snapshot))
    return summary


def report(p, summary, rule, audit, index, checks):
    text = [
        "# " + (p["title"] or "工科学位论文") + " · 项目核查",
        "",
        " · ".join(
            x
            for x in [p["school"], p["degree"], p["degree_type"], p["discipline"]]
            if x
        )
        or "院校信息待补充",
        "",
        "## 材料定位",
        "",
    ]
    for sid, d in index.items():
        text.append(
            f"- {sid}　{d['name']}　共 {d['records']} 条文本记录，{len(d['anchors'])} 个候选定位点"
        )
    text += (
        ["", "## 需复核事项", ""]
        + ["- " + s for s in summary["warnings"]]
        + ["- 规则冲突　" + k for k in rule["conflicts"]]
    )
    text += [
        "",
        "## 学校规则与原文位置",
        "",
        "| 字段 | 提取值 | 依据 |",
        "|---|---|---|",
    ]
    for k, v in rule["active"].items():
        loc = ", ".join(
            dict.fromkeys(
                f"{f['source']} {f['at']}"
                for f in rule["candidates"]
                if f["key"] == k and f["status"] == "explicit"
            )
        )
        if k in rule["decisions"]:
            loc = "人工核对　" + rule["decisions"][k]["basis"]
        text.append(f"| {k} | {v} | {loc} |")
    if audit:
        text += ["", "## 主稿初筛", "", audit["unit"], ""]
        for k, d in audit["counts"].items():
            if d["value"] is not None:
                text.append(f"- {k}　{d['value']}　{d['result']}")
        text.append(
            f"- 可比属性差异 {len(audit['format_differences'])} 项。未解析属性和编号检查见 audit.yaml。"
        )
        for field, label in [
            ("out_of_order", "首次引用顺序"),
            ("missing", "缺失编号"),
            ("duplicate", "重复编号"),
            ("duplicate_doi", "重复 DOI"),
            ("unparsed", "待核引用区间"),
            ("same_entry", "题录重复"),
        ]:
            if audit["citations"].get(field):
                text.append(
                    f"- {label} {len(audit['citations'][field])} 项，详见 audit.yaml"
                )
    if checks["checks"] or checks["warnings"] or checks["term_hits"]:
        text.extend(["", "## 写作记录复核", ""])
        text.extend("- " + w for w in checks["warnings"])
        text.extend(
            f"- {c['id']} {c['reason']}，影响 {'、'.join(c['sections']) or '待定位'}"
            for c in checks["checks"]
            if c["reason"]
        )
        text.append(
            f"- 术语待核位置 {len(checks['term_hits'])} 处。详见 consistency.yaml。"
            "核对标记只反映记录与版本，不能证明语义成立。"
        )
    if summary["best"]:
        text.extend(
            [
                "",
                "## 可用对照的分布",
                "",
                "改善量按指标方向计算。逐条等权，仅作描述，不能充当独立重复或显著性检验。",
                "",
                "| 研究 / 来源 | 方案 | 指标 | 对照数 | 改善 / 持平 / 下降 | 最小 / 中位 / 最大改善量 | 单位 |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for r in summary["distributions"]:
            text.append(
                "| {item} / {source} | {method} | {metric} | {count} | "
                "{improved} / {tied} / {declined} | {minimum} / {median} / {maximum} | "
                "{change_unit} |".format(**r)
            )
        text += [
            "",
            "## 依据已映射数据逐组复算",
            "",
            f"共复算 {summary['counts']['observations']} 项指标。以下按研究、来源、方案和指标各列出一条最优记录。",
            "",
            "| 来源 | 方案 | 对照条件 | 指标 | 基线 → 结果 | 改善量 |",
            "|---|---|---|---|---|---|",
        ]
        for r in summary["best"]:
            text.append(
                "| {source} {at} | {method} | {group} / {baseline} / {scenario} | {metric} | {before} → {after} | {improvement} {change_unit} |".format(
                    **r
                )
            )
    if summary["non_improvements"]:
        text += ["", "## 未提高的工况（含持平）", ""]
        for r in summary["non_improvements"][:12]:
            text.append(
                "- {source} {at}　{method} / {group} / {baseline} / {scenario}　{metric} {before} → {after}，改善量 {improvement} {change_unit}".format(
                    **r
                )
            )
        if len(summary["non_improvements"]) > 12:
            text.append("其余工况见 comparisons.tsv。")
    if summary["outline"]:
        text += ["", "## 章节规划", ""]
        for i, x in enumerate(summary["outline"], 1):
            text.append(
                f"{i}. {x['heading']}　{str(x.get('han') or '待定')}　{x.get('status', '建议')}"
            )
    text += ["", "提取规则、样式观测和人工判断分开保存。数值复算不代表实验可复现。"]
    return "\n".join(text) + "\n"


def context(base, cfg, paths, task, item=None):
    out = base / "generated"
    require(
        (out / "snapshot.yaml").is_file()
        and not out.is_symlink()
        and read(out / "snapshot.yaml")["signatures"] == signatures(base, cfg, paths),
        "输入或配置变化，请先 scan",
    )
    r = read(out / "school-rules.yaml")
    summary = read(out / "summary.yaml")
    kinds = TOPICS[task]

    def scoped(d):
        return {k: v for k, v in d.items() if k.startswith(kinds)}

    project = cfg["project"]
    works = [x for x in cfg["research"]["items"] if not item or x["id"] == item]
    if item:
        require(works, "没有该研究 ID")
    domains = sorted(
        {x["type"] for x in works} | set(project["domains"] if not item else [])
    )
    result = dict(
        task=task,
        project={
            k: v for k, v in project.items() if k not in ["sources", "manuscript"]
        },
        rules=scoped(r["active"]),
        conflicts=scoped(r["conflicts"]),
        warnings=summary["warnings"],
        sections=cfg["progress"]["sections"],
        notes=cfg["progress"]["notes"],
        guide_files=["references/domains/" + d + ".md" for d in domains],
    )
    if task in (
        "outline",
        "methods",
        "review",
        "defense",
        "argument",
        "chapter",
        "introduction",
        "conclusion",
        "revision",
        "consistency",
        "results",
    ):
        result["outline"] = summary["outline"]
    if task not in ("format", "citations"):
        result["research"] = works
        if any(w.get("evidence") for w in works):
            result["evidence_scope"] = (
                "research.evidence 只核对位置和短句。claim 是定位说明，论断需另查原文。"
            )
        if task in (
            "abstract",
            "results",
            "review",
            "defense",
            "ideas",
            "argument",
            "chapter",
            "conclusion",
            "revision",
            "consistency",
        ):
            result["distributions"] = [
                x for x in summary["distributions"] if not item or x["item"] == item
            ]
            result["unassigned_count"] = summary["unassigned_count"]
            result["best"] = [
                x for x in summary["best"] if not item or x["item"] == item
            ]
            exceptions = [
                x for x in summary["non_improvements"] if not item or x["item"] == item
            ]
            result["non_improvement_count"] = len(exceptions)
            result["non_improvements"] = exceptions[:12]
    if task in (
        "format",
        "citations",
        "abstract",
        "methods",
        "results",
        "chapter",
        "introduction",
        "literature",
        "conclusion",
    ):
        result["source_clauses"] = [
            c for c in r["clauses"] if any(k.startswith(kinds) for k in c["topics"])
        ]
    if task in (
        "format",
        "review",
        "citations",
        "outline",
        "abstract",
        "revision",
        "consistency",
    ):
        result["audit"] = read(out / "audit.yaml")
    if "writing" in cfg and task not in ("format", "ideas"):
        result["writing"] = writing.select(
            cfg["writing"], read(out / "consistency.yaml"), task, item
        )
    if task == "revision":
        manuscript = project.get("manuscript")
        result["feedback"] = writing.feedback(
            base.parent / manuscript if manuscript else None
        )
    return result


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path)
    sub = parser.add_subparsers(dest="cmd", required=True)
    initp = sub.add_parser("init")
    for key in ("title", "school", "discipline", "degree-type"):
        initp.add_argument("--" + key, default="")
    initp.add_argument("--degree", choices=["硕士", "博士", "本科", ""], default="")
    initp.add_argument("--goal", type=int)
    initp.add_argument("--manuscript")
    for key in ("domain", "template", "source"):
        initp.add_argument(
            "--" + key,
            action="append",
            default=[],
            choices=list(DOMAINS) if key == "domain" else None,
        )
    sub.add_parser("scan").add_argument("--accept-changes", action="store_true")
    sub.add_parser("writing", help="创建可选的论文论证与修订记录").add_argument(
        "--init", action="store_true", required=True
    )
    ctx = sub.add_parser("context")
    ctx.add_argument("task", choices=TOPICS)
    ctx.add_argument("--item")
    ideas = sub.add_parser("ideas", help="建立检索计划或核对并渲染研究设想，不联网")
    ideas.add_argument("--init", action="store_true")
    ideas.add_argument("--item")
    ideas.add_argument("--mode", choices=["prefer", "only", "offline"])
    ideas.add_argument("--site", action="append")
    ideas.add_argument("--query", action="append")
    args = parser.parse_args()
    root = args.project.expanduser().resolve()
    require(not root.is_relative_to(HOME), "论文项目必须与 Skill 目录分离")
    base = root / ".thesis"
    if args.cmd == "init":
        init(base, args)
    cfg, paths = load(base)
    if args.cmd == "writing":
        dest = base / "writing.yaml"
        require(not dest.exists(), "写作记录已存在，请继续维护")
        context(base, cfg, paths, "argument")
        data = writing.empty()
        validate("writing", data)
        with dest.open("x", encoding="utf-8") as f:
            f.write(dump(data))
        cfg, paths = load(base)
        scan(base, cfg, paths)
        print(dest)
    elif args.cmd == "ideas":
        paper = base / "ideas.yaml"
        require(not paper.is_symlink(), "拒绝读取链接")
        if args.init:
            require(not paper.exists(), "已有研究设想，请先归档或继续维护当前文件")
            data = innovation.plan(args, cfg, paths)
        else:
            require(
                not any((args.item, args.mode, args.site, args.query)),
                "已有项目请在 ideas.yaml 修改检索偏好",
            )
            require(paper.is_file(), "先运行 ideas --init")
            data = read(paper)
        validate("ideas", data)
        context(base, cfg, paths, "ideas", data["item"])
        report_text = innovation.render(data, cfg, paths)
        if args.init:
            save(paper, dump(data))
        output = base / "generated" / "ideas.md"
        save(output, report_text)
        print(output)
    elif args.cmd == "context":
        print(dump(context(base, cfg, paths, args.task, args.item)))
    else:
        result = scan(base, cfg, paths, getattr(args, "accept_changes", False))
        print(dump(result["counts"]))
        print(base / "generated/report.md")


if __name__ == "__main__":
    try:
        cli()
    except (ValueError, KeyError, OSError, yaml.YAMLError, ArithmeticError) as e:
        sys.exit("未完成核查。" + str(e))
