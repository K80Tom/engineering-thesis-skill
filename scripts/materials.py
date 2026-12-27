"""Read files only on explicit selection. Preserve locators, not a second copy of each document."""

import csv
import hashlib
import re
import unicodedata
from pathlib import Path


def fingerprint(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def clean(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def read_table(p, *, with_formats=False):
    p = Path(p)
    if p.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook

        book = load_workbook(p, read_only=True, data_only=True)
        try:
            for sheet in book:
                for i, row in enumerate(sheet.iter_rows(), 1):
                    values = ["" if c.value is None else str(c.value) for c in row]
                    record = (f"{sheet.title}!{i}", values)
                    # Keep raw strings for locators. Only the calculator needs formats.
                    if with_formats:
                        record += ([c.number_format or "" for c in row],)
                    yield record
        finally:
            book.close()
    else:
        with p.open(encoding="utf-8-sig", newline="") as f:
            for i, row in enumerate(
                csv.reader(f, delimiter="\t" if p.suffix.lower() == ".tsv" else ","), 1
            ):
                record = (f"row {i}", row)
                yield record + ([""] * len(row),) if with_formats else record


def lines(p, page_number=None):
    p = Path(p)
    ext = p.suffix.lower()
    if ext == ".docx":
        from docx import Document

        doc = Document(p)
        for i, para in enumerate(doc.paragraphs, 1):
            if para.text.strip():
                yield f"P{i}", para.text.strip()
        for i, t in enumerate(doc.tables, 1):
            for j, r in enumerate(t.rows, 1):
                yield f"T{i}R{j}", " | ".join(c.text.strip() for c in r.cells)
    elif ext == ".pdf":
        import pdfplumber

        with pdfplumber.open(p) as pdf:
            for i, page in enumerate(pdf.pages, 1):
                if page_number is not None and i != page_number:
                    continue
                content = page.extract_text(x_tolerance=1.3) or ""
                if not content.strip():
                    yield f"p{i}", ""
                for j, s in enumerate(content.splitlines(), 1):
                    if s.strip():
                        yield f"p{i}:L{j}", s.strip()
    elif ext in {".csv", ".tsv", ".xlsx"}:
        for loc, row in read_table(p):
            yield loc, " | ".join(row)
    elif ext in {".txt", ".md", ".bib"}:
        for i, s in enumerate(p.read_text(encoding="utf-8-sig").splitlines(), 1):
            if s.strip():
                yield f"L{i}", s.strip()
    else:
        raise ValueError(f"暂不直接解析 {ext}，请用可读导出或另附说明")


def properties(nodes):
    from docx.oxml.ns import qn

    # Resolve base styles, direct paragraph formatting, then representative run properties.
    result = {}
    for el in nodes:
        if el is None:
            continue
        for c in el:
            tag = c.tag.rsplit("}", 1)[-1]
            val = c.get(qn("w:val"))
            if tag == "rFonts":
                for a in ["eastAsia", "ascii"]:
                    if c.get(qn("w:" + a)):
                        result[a] = c.get(qn("w:" + a))
            if tag == "sz" and val:
                result["size_pt"] = float(val) / 2
            if tag in ("b", "snapToGrid"):
                result[tag] = val not in ("0", "off", "false")
            if tag in ("jc", "outlineLvl") and val:
                result[tag] = val
            if tag == "ind":
                for a, scale in [("firstLineChars", 100), ("firstLine", 20)]:
                    x = c.get(qn("w:" + a))
                    if x is not None:
                        result[a] = int(x) / scale
            if tag == "spacing" and c.tag == qn("w:spacing") and el.tag == qn("w:pPr"):
                for a in ["before", "after", "line", "lineRule"]:
                    x = c.get(qn("w:" + a))
                    if x is not None:
                        result[a] = x if a == "lineRule" else int(x)
    if "line" in result and result.get("lineRule", "auto") == "auto":
        result["line_spacing"] = round(result["line"] / 240, 3)
    return result


def describe(para):
    from docx.oxml.ns import qn

    styles = []
    style = para.style
    seen = set()
    while style and style.style_id not in seen:
        seen.add(style.style_id)
        styles.insert(0, style.element)
        style = style.base_style
    ppr = [e.find(qn("w:pPr")) for e in styles] + [para._p.pPr]
    rpr = [e.find(qn("w:rPr")) for e in styles]
    run = max(para.runs, key=lambda r: len(r.text), default=None)
    if run is not None:
        if run.style is not None:
            rpr.append(run.style.element.find(qn("w:rPr")))
        rpr.append(run._r.rPr)
    return {"style": para.style.name, **properties(ppr + rpr)}


def layout(path):
    from docx import Document

    doc = Document(path)
    sections = []
    for i, s in enumerate(doc.sections, 1):
        data = {"section": i}
        for k in (
            "page_width",
            "page_height",
            "top_margin",
            "bottom_margin",
            "left_margin",
            "right_margin",
            "header_distance",
            "footer_distance",
            "gutter",
        ):
            val = getattr(s, k, None)
            if val is not None:
                data[k + "_mm"] = round(val.mm, 2)
        sections.append(data)
    examples = {}
    for i, p in enumerate(doc.paragraphs, 1):
        if not p.text.strip():
            continue
        name = p.style.name
        if name not in examples:
            examples[name] = {"location": f"P{i}", **describe(p)}
    return {"sections": sections, "samples": examples, "tables": len(doc.tables)}


def index_file(path, kind):
    path = Path(path)
    sample = []
    anchors = []
    blank = []
    titles = []
    n = 0
    for loc, s in lines(path):
        n += 1
        if not s:
            blank.append(loc)
        if s and len(sample) < 4:
            sample.append(s[:150])
        if (
            len(titles) == n - 1
            and n <= 5
            and s
            and not re.search(
                r"@|School of|University|[0-9](?:st|nd|rd|th)|Abstract|摘要|作者|^\d+[. ]|ORCID",
                s,
            )
            and not re.search(r"[A-Za-z]\d(?:,|\[|\()", s)
        ):
            titles.append(s)
        if re.match(
            r"(?i)^(table\s+[ivx\d]+[. :]|fig(?:ure)?\.?\s*\d+|[1-9](?:\.\d+)*\s+[A-Z]|[IVX]+\.\s+[A-Z]|abstract|摘要|第.{1,4}章|[表图]\s*\d)",
            s,
        ):
            if len(anchors) < 70:
                anchors.append({"at": loc, "excerpt": s[:110]})
    return {
        "kind": kind,
        "sha256": fingerprint(path),
        "name": path.name,
        "records": n,
        "sample": sample,
        "heading_candidate": " ".join(titles[:5])[:220],
        "anchors": anchors,
        "empty_pages": blank,
    }
