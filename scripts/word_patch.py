"""Replace unambiguous plain paragraphs in a fresh docx copy. Never overwrite."""

import argparse
import io
import json
import sys
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from lxml import etree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
DOC = "word/document.xml"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def content(p):
    return "".join(node.text or "" for node in p.iter(W + "t"))


def canonical(node):
    return ET.tostring(node, method="c14n")


def replace_plain(p, new):
    require(p.getparent().tag == W + "body", "仅支持正文中的普通段落")
    extra = [c for c in p if c.tag not in (W + "pPr", W + "r")]
    if extra:
        require(
            len(extra) == 2
            and extra[0].tag == W + "bookmarkStart"
            and extra[1].tag == W + "bookmarkEnd"
            and extra[0].get(W + "name") == "_GoBack"
            and extra[0].getnext() is extra[1]
            and extra[0].get(W + "id") == extra[1].get(W + "id"),
            "检测到范围书签、公式、链接或其他结构",
        )
    require(
        not any(
            c.tag in (W + "sectPr", W + "numPr") or str(c.tag).endswith("Change")
            for c in p.iter()
        ),
        "存在分节、编号或修订",
    )
    formats = set()
    nodes = []
    for r in p.findall(W + "r"):
        require(
            all(c.tag in (W + "rPr", W + "t") for c in r),
            "检测到域、制表符、换行或其他非纯文本",
        )
        pr = r.find(W + "rPr")
        formats.add(canonical(pr) if pr is not None else b"")
        nodes.extend(r.findall(W + "t"))
    require(nodes and len(formats) == 1, "段内格式不统一或无文本")
    # Keep run boundaries where possible, including WPS's zero-width _GoBack marker.
    start = 0
    for i, t in enumerate(nodes):
        end = (
            len(new)
            if i == len(nodes) - 1
            else min(start + len(t.text or ""), len(new))
        )
        while start < end < len(new) and (new[end - 1].isspace() or new[end].isspace()):
            end += 1
        t.text = new[start:end]
        start = end


def patch(src, plan, dest):
    require(src.suffix.lower() == dest.suffix.lower() == ".docx", "源和输出需为 docx")
    require(not dest.exists(), "输出已存在，禁止覆盖")
    require(isinstance(plan, list) and plan, "需要非空替换列表")
    with ZipFile(src) as z:
        names = z.namelist()
        require(
            len(names) == len(set(names))
            and not any(s.startswith("_xmlsignatures/") for s in names),
            "发现重名文件或数字签名",
        )
        root = ET.fromstring(
            z.read(DOC), ET.XMLParser(resolve_entities=False, no_network=True)
        )
        require(not root.getroottree().docinfo.doctype, "不支持文档类型声明")
        paras = list(root.iter(W + "p"))
        original = [content(p) for p in paras]
        expected = list(original)
        todo = {}
        for item in plan:
            require(
                isinstance(item, dict) and set(item) == {"old", "new"},
                "每项仅支持 old 和 new",
            )
            a, b = item["old"], item["new"]
            require(
                all(isinstance(t, str) and t.strip() for t in (a, b)) and a != b,
                "文本为空或未变化",
            )
            require(
                b.strip() == b and not set("\r\n\t") & set(b),
                "每次替换一整段，不在首尾补空格",
            )
            require(
                original.count(a) == 1, "原段落须唯一，匹配数 " + str(original.count(a))
            )
            i = original.index(a)
            require(i not in todo, "计划重复定位同一段")
            todo[i] = b
            expected[i] = b
        oldxml = canonical(root)
        for i, b in todo.items():
            replace_plain(paras[i], b)
        package = io.BytesIO()
        with ZipFile(package, "w") as out:
            for part in z.infolist():
                data = (
                    ET.tostring(
                        root, encoding="UTF-8", xml_declaration=True, standalone=True
                    )
                    if part.filename == DOC
                    else z.read(part.filename)
                )
                out.writestr(part.filename, data, compress_type=part.compress_type)
        with ZipFile(package) as result:
            require(
                result.namelist() == names
                and all(result.read(n) == z.read(n) for n in names if n != DOC),
                "其他部件发生变化",
            )
            verify = ET.fromstring(result.read(DOC))
            ps = list(verify.iter(W + "p"))
            require([content(p) for p in ps] == expected, "文本回读不符")
            before = ET.fromstring(z.read(DOC))
            prev = list(before.iter(W + "p"))
            for i in todo:
                for a, b in zip(ps[i].iter(W + "t"), prev[i].iter(W + "t")):
                    a.text = b.text
            require(canonical(verify) == oldxml, "检测到文字以外的结构差异")
    with dest.open("xb") as f:
        f.write(package.getvalue())
    print(f"已核验 {len(todo)} 段，仅修改目标文本。副本 {dest}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ("source", "plan", "output"):
        ap.add_argument(arg, type=Path)
    args = ap.parse_args()
    try:
        patch(
            args.source,
            json.loads(args.plan.read_text(encoding="utf-8-sig")),
            args.output,
        )
    except (OSError, ValueError, KeyError, BadZipFile, ET.Error) as exc:
        sys.exit(f"替换未完成。{exc}")
