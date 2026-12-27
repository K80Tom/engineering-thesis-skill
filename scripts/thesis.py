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
    return yaml.load(
        path.read_text(encoding="utf-8"),
        Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader),
    )


def save(path, text):
    require(not path.is_symlink(), "拒绝写入符号链接")
    if path.is_file() and path.read_bytes() == text.encode("utf-8"):
        return
    with tempfile.NamedTemporaryFile(
        dir=path.parent, mode="w", encoding="utf-8", newline="\n", delete=False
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


def intact(path, snapshot):
    """Only reuse outputs belonging to the last successful scan."""
    expected = snapshot.get("outputs", {}).get(path.name)
    return bool(
        expected
        and not path.is_symlink()
        and path.is_file()
        and fingerprint(path) == expected
    )


def parser_versions():
    from importlib.metadata import PackageNotFoundError, version

    versions = {"python": sys.version}
    for name in (
        "PyYAML",
        "python-docx",
        "lxml",
        "openpyxl",
        "pdfplumber",
        "pdfminer.six",
    ):
        try:
            versions[name] = version(name)
        except PackageNotFoundError:
            pass
    return versions


def verify_quotes(sid, path, anchors):
    """Check each referenced page once, including multiple anchors on the same page."""
    pages = {}
    for at, quote in anchors:
        page = re.match(r"p([0-9]+)", at)
        pages.setdefault(int(page[1]) if page else None, []).append(
            (at, quote.casefold())
        )
    for page, pending in pages.items():
        for loc, text in lines(path, page):
            text = text.casefold()
            pending = [
                (at, q)
                for at, q in pending
                if not ((loc == at or loc.startswith(at + ":")) and q in text)
            ]
            if not pending:
                break
        if pending:
            raise ValueError(f"{sid} {pending[0][0]} 未找到证据短句，请复核")


def scan(base, cfg, paths, accept=False, *, full=False):
    out = base / "generated"
    require(not out.is_symlink(), "拒绝写入重定向目录")
    out.mkdir(exist_ok=True)
    prev = out / "snapshot.yaml"
    require(not prev.is_symlink(), "拒绝读取链接快照")
    before = read(prev) if prev.is_file() else {}
    sig = signatures(base, cfg, paths)
    profile = cfg["project"]
    versions = {
        k: (sig[k], p.name, profile["sources"][k]["kind"]) for k, p in paths.items()
    }
    keys = {
        "engine": writing.digest([sig["engine"], sig["schemas"], parser_versions()])
    }
    old_keys = {} if full else before.get("cache", {})
    if keys["engine"] != old_keys.get("engine"):
        old_keys = {}

    def reuse(key, dependencies, *files):
        keys[key] = writing.digest(dependencies)
        return keys[key] == old_keys.get(key) and all(
            intact(out / f, before) for f in files
        )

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
    rule_inputs = [
        [(k, versions[k]) for k in template],
        profile["degree"],
        profile["degree_type"],
        cfg["decisions"],
        origins,
    ]
    if reuse("rules", rule_inputs, "school-rules.yaml"):
        result = read(out / "school-rules.yaml")
    else:
        result = parse_all(
            template, profile["degree"], cfg["decisions"], profile["degree_type"]
        )
        for key in sorted(pending):
            result["decisions"].pop(key, None)
            result["active"].pop(key, None)
            result["conflicts"][key] = [
                c for c in result["candidates"] if c["key"] == key
            ]
            result["issues"].append(
                f"{key} 规范来源变化，旧决定暂停，核对后更新依据与 source_hashes"
            )
    validate("school-rules", result)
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
    prior_index = (
        read(out / "index.yaml")
        if old_keys and intact(out / "index.yaml", before)
        else {}
    )
    index = {}
    for sid, p in paths.items():
        if reuse("index:" + sid, versions[sid]) and sid in prior_index:
            index[sid] = prior_index[sid]
        else:
            index[sid] = index_file(p, profile["sources"][sid]["kind"])
    works = cfg["research"]["items"]
    anchors = {}
    for work in works:
        for a in work.get("evidence", []):
            anchors.setdefault(a["source"], []).append((a["at"], a["quote"]))
    for sid, quotes in anchors.items():
        if not reuse("quotes:" + sid, [versions[sid], quotes]):
            verify_quotes(sid, paths[sid], quotes)

    tables = {t["source"]: versions[t["source"]] for t in cfg["metrics"]["tables"]}
    owners = [(x["id"], x["sources"], x["title"], x["methods"]) for x in works]
    if reuse(
        "metrics", [tables, cfg["metrics"], owners], "summary.yaml", "comparisons.tsv"
    ):
        previous = read(out / "summary.yaml")
        metrics = {
            k: previous[k]
            for k in ("best", "distributions", "unassigned_count", "non_improvements")
        }
        totals = {k: previous["counts"][k] for k in ("observations", "checked_deltas")}
        rows = None
    else:
        rows = calculate(paths, cfg["metrics"], works)
        shared = {s for s in paths if sum(s in x["sources"] for x in works) > 1}
        usable = [r for r in rows if r["source"] not in shared or r["item"]]
        totals = dict(
            observations=len(rows),
            checked_deltas=sum(r["reported_checked"] for r in rows),
        )
        metrics = dict(
            best=best(usable),
            distributions=distributions(usable),
            unassigned_count=len(rows) - len(usable),
            non_improvements=[r for r in usable if Decimal(r["improvement"]) <= 0],
        )
    manuscript = base.parent / profile["manuscript"] if profile["manuscript"] else None
    draft = [sig.get("manuscript"), profile["manuscript"]]
    audit_inputs = [
        draft,
        result["active"],
        profile.get("body_start"),
        profile["target_han"],
    ]
    if reuse("audit", audit_inputs, "audit.yaml"):
        audit = read(out / "audit.yaml")
    else:
        audit = inspect(manuscript, result["active"], profile) if manuscript else {}
    studies = {
        sid: version for sid, version in versions.items() if version[2] == "study"
    }
    check_inputs = [draft, studies, works, cfg["metrics"], cfg.get("writing")]
    if reuse("writing", check_inputs, "consistency.yaml"):
        checks = read(out / "consistency.yaml")
    else:
        checks = writing.inspect(cfg, sig, manuscript)
    outline = plan(cfg, audit)
    warnings = list(result["issues"]) + cfg["research"]["warnings"]
    if metrics["unassigned_count"]:
        warnings.append(
            f"共享来源有 {metrics['unassigned_count']} 项归属不明，已排除出写作统计。"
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
        **totals,
    }
    summary = {
        "counts": stats,
        "warnings": warnings,
        **metrics,
        "outline": outline,
    }
    require(sig == signatures(base, cfg, paths), "扫描期间源文件发生修改，请重试")
    snapshot = {
        "signatures": sig,
        "sources": {k: sig[k] for k in paths},
        "rules": result["active"],
        "decision_origins": origins,
        "cache": keys,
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
    if rows is not None:
        save(out / "comparisons.tsv", tabulate(rows))
    else:
        require(
            intact(out / "comparisons.tsv", before), "扫描期间复算明细发生修改，请重试"
        )
    save(out / "report.md", report(profile, summary, result, audit, index, checks))
    if before and changes:
        save(
            out / "last-changes.yaml", dump({"sources": sorted(changes), "rules": diff})
        )
    (out / "pending-changes.yaml").unlink(missing_ok=True)
    snapshot["outputs"] = {
        name: fingerprint(out / name) for name in (*outputs, "comparisons.tsv")
    }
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


def context(base, cfg, paths, task, item=None, *, section=None, full=False):
    out = base / "generated"
    snapshot = out / "snapshot.yaml"
    require(
        not out.is_symlink() and snapshot.is_file() and not snapshot.is_symlink(),
        "缺少有效快照，请先 scan",
    )
    state = read(snapshot)
    require(
        state["signatures"] == signatures(base, cfg, paths), "输入或配置变化，请先 scan"
    )

    def generated(name):
        path = out / name
        require(intact(path, state), f"{name} 缺失或已变化，请先 scan")
        return read(path)

    focus = None
    if section is not None:
        require(
            not full
            and task
            in (
                "polish",
                "chapter",
                "methods",
                "results",
                "introduction",
                "literature",
            ),
            "--section 仅用于局部写作，不与 --full 合用",
        )
        focus = writing.Section(cfg.get("writing", {}), section, item)
        item = focus.item
    r = generated("school-rules.yaml")
    summary = generated("summary.yaml")
    if task != "polish" or full:
        require(
            intact(out / "comparisons.tsv", state), "复算明细缺失或已变化，请先 scan"
        )
    kinds = TOPICS[task]

    def scoped(d):
        return {k: v for k, v in d.items() if k.startswith(kinds)}

    project = cfg["project"]
    works = [x for x in cfg["research"]["items"] if not item or x["id"] == item]
    if item:
        require(works, "没有该研究 ID")
    if task == "polish" and not full:
        # Expression only. Keep local vocabulary and warnings, never supply new factual claims.
        result = dict(
            task=task,
            project={"title": project["title"], "preferences": project["preferences"]},
            rules=scoped(r["active"]),
            conflicts=scoped(r["conflicts"]),
            warnings=summary["warnings"],
            research=[dict(id=w["id"], terms=w.get("terms", [])) for w in works],
        )
        if focus:
            result["section"] = section
        if "writing" in cfg:
            audit = generated("consistency.yaml")
            result["writing"] = writing.vocabulary(cfg["writing"], item, focus)
            pending = sum(bool(row["reason"]) for row in audit["checks"])
            if pending or audit["warnings"]:
                result["check_notice"] = (
                    f"全项目 {pending} 条论点待核，{len(audit['warnings'])} 条提示。"
                    "涉及论断或术语冲突时查 context consistency。"
                )
        return result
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
        result["audit"] = generated("audit.yaml")
    if "writing" in cfg and task not in ("format", "ideas"):
        result["writing"] = writing.select(
            cfg["writing"], generated("consistency.yaml"), task, item, focus
        )
    if focus:
        result["section"] = section
        # Notes have no structured section binding. Keep explicit prerequisites instead.
        result.pop("notes")
        uses = {
            writing.section_key(label)
            for ch in result["writing"].get("chapters", [])
            for label in ch.get("uses", [])
        }
        result["sections"] = [
            row
            for row in result["sections"]
            if focus.matches(row["name"]) or writing.section_key(row["name"]) in uses
        ]
        if "outline" in result:
            result["outline"] = [
                row
                for row in result["outline"]
                if focus.matches(row["heading"])
                or writing.section_key(row["heading"]) == focus.key.split(".")[0]
                or row["heading"] == works[0]["title"]
            ]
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
    scanp = sub.add_parser("scan")
    scanp.add_argument("--accept-changes", action="store_true")
    scanp.add_argument(
        "--full", action="store_true", help="忽略复用结果，完整解析并复算"
    )
    sub.add_parser("writing", help="创建可选的论文论证与修订记录").add_argument(
        "--init", action="store_true", required=True
    )
    ctx = sub.add_parser("context")
    ctx.add_argument("task", choices=TOPICS)
    ctx.add_argument("--item")
    ctx.add_argument("--section", help="按写作记录限定章节，例如 3.3")
    ctx.add_argument("--full", action="store_true", help="polish 取原版完整项目上下文")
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
        print(
            dump(
                context(
                    base,
                    cfg,
                    paths,
                    args.task,
                    args.item,
                    section=args.section,
                    full=args.full,
                )
            )
        )
    else:
        result = scan(
            base,
            cfg,
            paths,
            getattr(args, "accept_changes", False),
            full=getattr(args, "full", False),
        )
        print(dump(result["counts"]))
        print(base / "generated/report.md")


if __name__ == "__main__":
    try:
        cli()
    except ModuleNotFoundError as e:
        sys.exit(
            f"此步骤需 {e.name}，请在当前 Python 环境安装 requirements.txt 中的相应依赖。"
        )
    except (ValueError, KeyError, OSError, yaml.YAMLError, ArithmeticError) as e:
        sys.exit("未完成核查。" + str(e))
