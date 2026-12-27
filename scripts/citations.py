"""Check explicit reference labels. Never rewrite citation fields or infer support."""

import re
from collections import defaultdict

from materials import clean


def doi_key(text):
    match = re.search(r"10\.\d{4,9}/[-._;()/:A-Z0-9]+", text, re.I)
    if not match:
        return ""
    key = match[0].casefold().rstrip(".,;")
    while key.count(")") > key.count("("):
        key = key[:-1]
    return key


def inspect_citations(body, refs, rules):
    first = {}
    invalid = []
    for loc, text in body:
        for seg in re.findall(r"[\[［]([\d,，、\s–—-]+)[\]］]", text):
            for token in re.split("[,，、]", seg):
                m = re.fullmatch(r"(\d{1,6})(?:[–—-](\d{1,6}))?", clean(token))
                if not m:
                    invalid.append(dict(at=loc, value=token))
                    continue
                a, b = int(m[1]), int(m[2] or m[1])
                if a < 1 or not 0 <= b - a <= 500:
                    invalid.append(dict(at=loc, value=token))
                    continue
                for number in range(a, b + 1):
                    first.setdefault(number, loc)
    listed = []
    dois = defaultdict(set)
    entries = defaultdict(set)
    for s in refs:
        label = re.match(r"^\[(\d{1,6})\](.*)", clean(s))
        if not label:
            continue
        n = int(label[1])
        listed.append(n)
        doi = doi_key(s)
        if doi:
            dois[doi].add(n)
        elif label[2]:
            entries[label[2].casefold()].add(n)

    result = {"status": "未识别完整的显式编号，需人工核对"}
    if listed and body:
        result = {
            "missing": sorted(first.keys() - set(listed)),
            "unused": sorted(set(listed) - first.keys()),
            "duplicate": sorted({n for n in listed if listed.count(n) > 1}),
        }
        if not first:
            result["status"] = "正文未定位显式编号，复核自动域和未使用项"
    if invalid:
        result["unparsed"] = invalid
    if first and rules.get("references.order") == "首次引用顺序":
        result["first_appearance"] = list(first)
        result["out_of_order"] = [
            {"at": first[n], "expected": i, "found": n}
            for i, n in enumerate(first, 1)
            if i != n
        ]
    duplicates = {key: sorted(v) for key, v in dois.items() if len(v) > 1}
    if duplicates:
        result["duplicate_doi"] = duplicates
    repeated = [sorted(v) for v in entries.values() if len(v) > 1]
    if repeated:
        result["same_entry"] = repeated
    return result
