"""Auditable comparisons from user-mapped tables. No preselected disciplines or indicators."""

import csv
import io
import re
from decimal import ROUND_HALF_UP, Decimal as D
from statistics import median

from materials import clean, lines, read_table


def require(test, message):
    if not test:
        raise ValueError(message)


def compare(a, b, metric):
    a, b = D(str(a)), D(str(b))
    require(a.is_finite() and b.is_finite(), "数值不完整")
    mode = metric["mode"]
    if mode == "percentage_point":
        require(
            metric["unit"] == "%" and min(a, b) >= 0 and max(a, b) <= 100,
            "百分点需要 0 至 100 的百分数",
        )
    delta = b - a
    if mode == "relative_percent":
        require(a > 0, "相对变化需要正基线，零值或负值请改用绝对差")
        delta = delta / a * 100
    return delta, delta if metric["direction"] == "max" else -delta


def percent_format(fmt):
    # Literal % characters (escaped, quoted, padding) do not scale a cell.
    fmt = re.sub(r'"[^"]*"|[\\_*].|\[[^]]*\]', "", fmt)
    return "%" in fmt.split(";")[0]


def percentage(value, fmt, scale, where):
    """Convert one unambiguous input to the 0–100 scale, exactly once."""
    suffix = value.endswith(("%", "％"))
    formatted = percent_format(fmt) and not suffix
    if (formatted and scale == "percent") or (suffix and scale == "fraction"):
        raise ValueError(f"{where} 百分比表示与 input_scale 冲突")
    if suffix:
        return value[:-1].strip()
    if formatted or scale == "fraction":
        return str(D(value) * 100)
    return value


def normalize(metric, where, a, b, reported, formats):
    scale = metric.get("input_scale", "auto")
    if metric["unit"] == "%":
        encoded = [
            percent_format(fmt) or value.endswith(("%", "％"))
            for value, fmt in zip((a, b), formats)
        ]
        require(
            scale != "auto" or encoded[0] == encoded[1],
            f"{where} 两列百分比格式不一致，请核实尺度并统一格式",
        )
        a = percentage(a, formats[0], scale, where)
        b = percentage(b, formats[1], scale, where)
    else:
        require(
            scale == "auto" and not any(map(percent_format, formats[:2])),
            f"{where} 百分比格式或尺度与指标单位不符",
        )
    # Reported deltas have their own units and never inherit an input fraction.
    if reported is not None and (
        metric["mode"] == "relative_percent" or metric["unit"] == "%"
    ):
        reported = percentage(reported, formats[2], "auto", where)
    return a, b, reported


def entry(
    plan,
    where,
    group,
    base,
    method,
    case,
    metric,
    a,
    b,
    reported=None,
    controls="",
    formats=("", "", ""),
    item=None,
):
    a, b, reported = normalize(
        metric,
        where,
        str(a),
        str(b),
        None if reported is None else str(reported),
        formats,
    )
    delta, gain = compare(a, b, metric)
    if reported is not None:
        expected = delta
        if "reported_decimals" in metric:
            expected = delta.quantize(
                D(1).scaleb(-metric["reported_decimals"]), rounding=ROUND_HALF_UP
            )
        require(
            D(reported) == expected,
            f"{where} {case} {metric['name']} 标注差值与复算不一致",
        )
    unit = {
        "percentage_point": "百分点",
        "relative_percent": "%",
        "absolute": metric["unit"],
    }[metric["mode"]]
    return dict(
        source=plan["source"],
        at=where,
        group=group,
        baseline=base,
        method=method,
        scenario=case,
        metric=metric["name"],
        unit=metric["unit"],
        before=str(a),
        after=str(b),
        delta=str(delta),
        improvement=str(gain),
        change_unit=unit,
        controls=controls,
        reported_checked=reported is not None,
        item=item or plan.get("item", ""),
    )


def sheet_rows(path, plan, metrics):
    header = None
    for at, row, formats in read_table(path, with_formats=True):
        if "!" in at and not at.startswith(plan.get("sheet", "") + "!"):
            continue
        if not any(row):
            continue
        if header is None:
            header = [x.strip() for x in row]
            require(len(set(header)) == len(header), "列名重复")
            continue
        require(len(row) == len(header), f"{at} 列数不一致")
        data = dict(zip(header, row))
        x = {k: data[v].strip() for k, v in plan["columns"].items()}
        styles = dict(zip(header, formats))
        if "item" in x:
            require(
                x["item"] and not plan.get("item"), f"{at} 研究 ID 为空或与整表指定重复"
            )
        yield entry(
            plan,
            at,
            x.get("group", ""),
            x.get("baseline", "基线"),
            x.get("method", plan.get("method", "方案")),
            x.get("scenario", ""),
            metrics[x["metric"]],
            x["before"],
            x["after"],
            x.get("reported"),
            formats=tuple(
                styles.get(plan["columns"].get(k), "")
                for k in ("before", "after", "reported")
            ),
            item=x.get("item"),
        )


def pdf_rows(path, plan, metrics):
    """Grouped numeric rows with optional signed deltas, described by the local project."""
    selected = [
        (loc, text)
        for loc, text in lines(path, plan["page"])
        if loc.startswith("p" + str(plan["page"]) + ":")
    ]
    require(selected, "指定页无文本")
    header = clean(" ".join(s for loc, s in selected[: plan["header_lines"]])).lower()
    cursor = 0
    for h in plan["header_order"]:
        token = clean(h).lower()
        pos = header.find(token, cursor)
        require(pos >= 0, f"{h} 表头或顺序有变化，需核对")
        cursor = pos + len(token)
    units = plan["metrics"]
    cases = plan["scenarios"]
    controls = plan.get("constant_columns", {})
    skip = plan.get("skip_columns", 0)
    group = base = None
    count = 0
    for at, s in selected:
        kind = None
        for k in ("group", "baseline", "result"):
            if k + "_prefix" in plan and clean(s).startswith(
                clean(plan[k + "_prefix"])
            ):
                kind = k
                break
        if not kind:
            continue
        label = re.split(r"\[|\s+[-+]?\d+\.\d+", s, maxsplit=1)[0].strip()
        label = clean(label)
        if kind == "group":
            require(group is None and base is None, "分组或条件行重复，检查表格")
            group = label[len(clean(plan["group_prefix"])) :]
            continue
        if kind == "baseline":
            require(
                base is None and (group is not None or "group_prefix" not in plan),
                f"{at} 未配对基准行",
            )
            base = label[len(clean(plan["baseline_prefix"])) :]
            base_at = at
            numbers = re.findall(r"[-+]?\d+\.\d+", s)
            require(
                len(numbers) == skip + len(cases) * len(units), f"{at} 基线数目不符"
            )
            continue
        require(base is not None, f"{at} 缺少基准行")
        pairs = re.findall(r"([-+]?\d+\.\d+)\s*\(\s*([▲▼↑↓+-])\s*(\d+\.\d+)\s*\)", s)
        require(
            len(pairs) == len(cases) * len(units), f"{at} 增量列数不符，不推断缺失数据"
        )
        current = re.findall(r"[-+]?\d+\.\d+", s)
        require(len(current) == skip + len(pairs) * 2, f"{at} 结果列数不符")
        vals = []
        for name, index in controls.items():
            require(
                0 <= index < skip and D(numbers[index]) == D(current[index]),
                f"{at} 控制量 {name} 不同",
            )
            vals.append(name + "=" + numbers[index])
        for i, (b, arrow, amount) in enumerate(pairs):
            a = numbers[skip + i]
            delta = D(amount) * (-1 if arrow in ("▼", "↓", "-") else 1)
            yield entry(
                plan,
                base_at + " → " + at,
                group or "",
                base,
                plan.get("method", plan["result_prefix"]),
                cases[i // len(units)],
                metrics[units[i % len(units)]],
                a,
                b,
                delta,
                ", ".join(vals),
            )
        count += 1
        group = base = None
    require(
        count == plan["expected_groups"] and group is None and base is None,
        "条件组数量不符或有未配对行",
    )


def calculate(inputs, config, works=()):
    metrics = {m["name"]: m for m in config["metrics"]}
    require(len(metrics) == len(config["metrics"]), "重复指标")
    rows = []
    seen = set()
    owners = {}
    for work in works:
        for source in work["sources"]:
            owners.setdefault(source, {})[work["id"]] = work
    for plan in config["tables"]:
        path = inputs[plan["source"]]
        reader = sheet_rows if plan["format"] == "sheet" else pdf_rows
        n = 0
        for row in reader(path, plan, metrics):
            possible = owners.get(row["source"], {})
            if row["item"]:
                require(row["item"] in possible, f"{row['at']} 研究 ID 与来源不符")
            elif len(possible) == 1:
                row["item"] = next(iter(possible))
            elif possible:
                # Legacy shared file: exact labels only. Never guess from substrings.
                matches = [
                    i
                    for i, w in possible.items()
                    if row["method"] in [w["title"], *w["methods"]]
                ]
                if len(matches) == 1:
                    row["item"] = matches[0]
            key = tuple(
                row[k]
                for k in (
                    "source",
                    "item",
                    "group",
                    "baseline",
                    "method",
                    "scenario",
                    "metric",
                )
            )
            require(key not in seen, "对照条件重复，请将工况或重复实验编号纳入分组")
            seen.add(key)
            rows.append(row)
            n += 1
        require(n, "指定数据表无记录，XLSX 需指定工作表名")
    return rows


def tabulate(rows):
    out = io.StringIO()
    if rows:
        writer = csv.DictWriter(
            out, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        for r in rows:
            writer.writerow(
                {
                    k: (
                        "'" + v
                        if isinstance(v, str)
                        and re.match(r"^[=+@-]", v.lstrip())
                        and not re.fullmatch(r"[+-]?\d+(\.\d+)?", v)
                        else v
                    )
                    for k, v in r.items()
                }
            )
    return out.getvalue()


def best(rows):
    result = {}
    for row in rows:
        k = (
            row.get("item"),
            row["source"],
            row["method"],
            row["metric"],
            row["change_unit"],
        )
        if k not in result or D(row["improvement"]) > D(result[k]["improvement"]):
            result[k] = row
    return list(result.values())


def distributions(rows):
    """Describe mapped comparisons, not independent replicates or significance."""
    groups = {}
    keys = ("item", "source", "method", "metric", "change_unit")
    for row in rows:
        groups.setdefault(tuple(row[k] for k in keys), []).append(row)

    def stats(values):
        return dict(
            count=len(values),
            improved=sum(v > 0 for v in values),
            tied=values.count(0),
            declined=sum(v < 0 for v in values),
            minimum=str(min(values)),
            median=str(median(values)),
            maximum=str(max(values)),
            best_count=values.count(max(values)),
        )

    results = []
    for key, group in groups.items():
        values = [D(row["improvement"]) for row in group]
        cases = {}
        for row, value in zip(group, values):
            cases.setdefault(row["scenario"], []).append(value)
        record = dict(zip(keys, key))
        record.update(stats(values))
        if 1 < len(cases) <= 12:
            record["by_scenario"] = {k: stats(v) for k, v in cases.items()}
        results.append(record)
    return results
