"""Synthetic projects only. No network, no personal documents."""

import shutil
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from docx import Document
from docx.oxml import OxmlElement
from docx.shared import Pt
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import audit
import evidence
import materials
import rules
import thesis
import word_patch


class Cases(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.base = self.root / ".thesis"

    def text(self, name, s):
        p = self.root / name
        p.write_text(s, encoding="utf-8")
        return p

    def start(self, *args):
        with patch.object(
            sys,
            "argv",
            ["thesis", "--project", str(self.root), "init", *map(str, args)],
        ):
            thesis.cli()

    def test_two_schools(self):
        a = self.text("a.md", "中文摘要须在460-720字。关键词4~7个。")
        b = self.text("b.md", "中文摘要字数800至990字。")
        self.start("--template", a)
        cfg, paths = thesis.load(self.base)
        self.assertEqual(
            thesis.context(self.base, cfg, paths, "abstract")["rules"][
                "keywords.count"
            ],
            [4, 7],
        )
        self.root = self.root / "other"
        self.base = self.root / ".thesis"
        self.start("--template", b)
        cfg, paths = thesis.load(self.base)
        data = thesis.context(self.base, cfg, paths, "abstract")
        self.assertEqual(data["rules"], {"abstract.zh.length": [800, 990]})
        self.assertFalse(data["research"])
        self.assertIsNone(data["project"]["target_han"])

    def test_conflict(self):
        files = {
            "R1": self.text("a.md", "中文摘要500~700字。"),
            "R2": self.text("b.md", "中文摘要600至900字。"),
        }
        r = rules.parse_all(files, "硕士", {})
        self.assertFalse(r["active"])
        self.assertEqual(len(r["conflicts"]["abstract.zh.length"]), 2)
        choice = {
            "abstract.zh.length": {"value": [500, 700], "basis": "R1 示例补充规定"}
        }
        r = rules.parse_all(files, "硕士", choice)
        self.assertEqual(r["active"]["abstract.zh.length"], [500, 700])
        self.assertFalse(r["conflicts"])

    def test_degree_and_advice(self):
        r = rules.parse_all(
            {
                "R1": self.text(
                    "a.txt",
                    "硕士论文摘要400-550字。博士论文摘要700-999字。建议正文4至5万字。",
                )
            },
            "博士",
            {},
        )
        self.assertEqual(r["active"], {"abstract.zh.length": [700, 999]})

    def test_word_styles(self):
        doc = Document()
        doc.styles["Normal"].font.size = Pt(13)
        doc.add_paragraph("ABSTRACT")
        doc.add_paragraph("英文每段小四号。")
        doc.add_paragraph("KEY WORDS：X；Y；（五号，加黑）")
        doc.add_paragraph("图例").runs[0].font.size = Pt(9)
        p = self.root / "example.docx"
        doc.save(p)
        r = rules.parse_all({"R1": p}, "硕士", {})
        self.assertEqual(r["active"]["abstract.en.size_pt"], 12)
        self.assertEqual(r["active"]["keywords.en.size_pt"], 10.5)
        self.assertFalse(r["conflicts"])
        self.assertEqual(materials.layout(p)["samples"]["Normal"]["size_pt"], 13)
        self.assertEqual(materials.describe(Document(p).paragraphs[-1])["size_pt"], 9)

    def test_change_gate(self):
        p = self.text("t.txt", "中文摘要500-680字。")
        self.start("--template", p)
        cfg, paths = thesis.load(self.base)
        p.write_text("中文摘要400-500字。")
        with self.assertRaises(ValueError):
            thesis.context(self.base, cfg, paths, "abstract")
        with self.assertRaises(ValueError):
            thesis.scan(self.base, cfg, paths)
        self.assertTrue((self.base / "generated/pending-changes.yaml").exists())
        thesis.scan(self.base, cfg, paths, True)
        self.assertEqual(
            thesis.context(self.base, cfg, paths, "abstract")["rules"][
                "abstract.zh.length"
            ],
            [400, 500],
        )

    def test_new_without_materials(self):
        self.start()
        with self.assertRaises(ValueError):
            self.start()
        cfg, paths = thesis.load(self.base)
        ctx = thesis.context(self.base, cfg, paths, "outline")
        self.assertFalse(ctx["rules"] or ctx["outline"])

    def test_domains(self):
        self.start("--goal", 32100)
        cfg, paths = thesis.load(self.base)
        for k in thesis.DOMAINS:
            self.assertTrue((ROOT / "references/domains" / f"{k}.md").is_file())
        cfg["research"]["items"] = [
            dict(
                id=f"w{i}",
                title="模拟研究",
                type=k,
                sources=[],
                problem="试验",
                methods=[],
            )
            for i, k in enumerate(thesis.DOMAINS)
        ]
        thesis.validate("research", cfg["research"])
        outline = thesis.plan(cfg)
        self.assertEqual(sum(x["han"] for x in outline), 32100)
        self.assertTrue(
            any("系统" in x["heading"] or "实现与测试" in x["heading"] for x in outline)
        )

    def test_table_and_context(self):
        self.start("--source", ROOT / "examples/measurements.csv")
        for f in ("metrics.yaml", "research.yaml"):
            shutil.copy(ROOT / "examples" / f, self.base / f)
        cfg, paths = thesis.load(self.base)
        result = thesis.scan(self.base, cfg, paths)
        self.assertEqual(result["counts"]["observations"], 2)
        self.assertEqual(Decimal(result["best"][0]["improvement"]), 20)
        context = thesis.context(self.base, cfg, paths, "results", "queue")
        self.assertEqual(
            context["guide_files"], ["references/domains/software-system.md"]
        )
        self.assertNotIn("research", thesis.context(self.base, cfg, paths, "format"))
        cfg["research"]["items"][0]["evidence"][0]["quote"] = "不存在的证据"
        with self.assertRaises(ValueError):
            thesis.scan(self.base, cfg, paths)

    def test_xlsx(self):
        p = self.root / "table.xlsx"
        b = Workbook()
        b.active.title = "sample"
        b.active.append(["工况", "方案", "指标", "原值", "现值"])
        b.active.append(["A", "B", "延迟", 40, 20])
        b.save(p)
        b.close()
        spec = thesis.read(ROOT / "examples/metrics.yaml")
        spec["tables"][0]["sheet"] = "sample"
        self.assertEqual(
            Decimal(evidence.calculate({"S1": p}, spec)[0]["improvement"]), 50
        )

    def test_compare(self):
        m = {
            "name": "效率",
            "mode": "percentage_point",
            "unit": "%",
            "direction": "max",
        }
        self.assertEqual(evidence.compare("70", "78", m), (8, 8))
        with self.assertRaises(ValueError):
            evidence.compare("70", "101", m)
        m["mode"] = "relative_percent"
        with self.assertRaises(ValueError):
            evidence.compare("0", "12", m)
        m["mode"] = "absolute"
        m["direction"] = "min"
        self.assertEqual(evidence.compare("10.5", "10", m), (-0.5, 0.5))

    def test_grouped(self):
        table = [
            ("p3:L1", "功率 低负载 效率"),
            ("p3:L2", "环境: A [1]"),
            ("p3:L3", "基线: B [2] 1.00 65.50"),
            ("p3:L4", "优化组 1.00 66.50(▲1.00)"),
        ]
        spec = {
            "metrics": [
                {
                    "name": "效率",
                    "mode": "percentage_point",
                    "unit": "%",
                    "direction": "max",
                }
            ],
            "tables": [
                dict(
                    source="S1",
                    format="grouped_pdf",
                    page=3,
                    header_lines=1,
                    header_order=["功率", "低负载", "效率"],
                    expected_groups=1,
                    group_prefix="环境:",
                    baseline_prefix="基线:",
                    result_prefix="优化组",
                    skip_columns=1,
                    constant_columns={"功率": 0},
                    scenarios=["低负载"],
                    metrics=["效率"],
                )
            ],
        }
        with patch.object(evidence, "lines", return_value=table):
            self.assertEqual(
                evidence.calculate({"S1": "unused"}, spec)[0]["improvement"], "1.00"
            )
            table[-1] = ("p3:L4", "优化组 1.00 66.50(▲2.00)")
            with self.assertRaises(ValueError):
                evidence.calculate({"S1": "unused"}, spec)

    def test_citation_scope(self):
        f = self.text(
            "t.md",
            "# 摘要\n测试\n关键词：测试；性能\n# 1 绪论\n测量[1,3-4]\n参考文献\n[1] X\n[2] Y\n[2] Z\n[3] B\n致谢\n谢谢",
        )
        a = audit.inspect(f, {}, {})
        self.assertEqual(a["counts"]["body.length"]["value"], 4)
        self.assertEqual(a["citations"], dict(missing=[4], unused=[2], duplicate=[2]))

    def test_plain_copy(self):
        f = self.root / "t.docx"
        dest = self.root / "new.docx"
        doc = Document()
        doc.add_paragraph("段落")
        doc.add_paragraph("重复")
        doc.add_paragraph("重复")
        doc.add_paragraph("公式")._p.append(OxmlElement("m:oMath"))
        doc.save(f)
        original = f.read_bytes()
        for x in ("重复", "不存在", "公式"):
            with self.assertRaises(ValueError):
                word_patch.patch(f, [{"old": x, "new": "更改"}], dest)
        word_patch.patch(f, [{"old": "段落", "new": "确认稿"}], dest)
        self.assertEqual(Document(dest).paragraphs[0].text, "确认稿")
        with self.assertRaises(ValueError):
            word_patch.patch(f, [{"old": "段落", "new": "更改"}], dest)
        self.assertEqual(original, f.read_bytes())

    def test_mixed_results(self):
        f = self.text(
            "x.csv",
            "工况,方案,指标,原值,现值\n低,控制,延迟,30,15\n高,控制,延迟,25,30\n",
        )
        self.start("--source", f)
        shutil.copy(ROOT / "examples/metrics.yaml", self.base / "metrics.yaml")
        cfg, paths = thesis.load(self.base)
        thesis.scan(self.base, cfg, paths)
        ctx = thesis.context(self.base, cfg, paths, "abstract")
        self.assertEqual(ctx["non_improvement_count"], 1)
        self.assertEqual(ctx["non_improvements"][0]["scenario"], "高")

    def test_combined_bounds(self):
        r = rules.parse_all(
            {
                "R1": self.text(
                    "norm.txt", "摘要不少于410字，不超过760字，关键词3至6个。"
                )
            },
            "硕士",
            {},
        )
        self.assertEqual(r["active"]["abstract.zh.length"], [410, 760])
        self.assertEqual(r["active"]["keywords.count"], [3, 6])

    def test_packaging(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import package

        for path in (
            ".thesis/research.yaml",
            "my.docx",
            "scripts/paper.py",
            "private.pdf",
        ):
            with self.assertRaises(ValueError):
                package.examine(path, b"ignored")
        with self.assertRaises(ValueError):
            package.examine("SKILL.md", ("gh" + "p_" + "a" * 25).encode())
        with self.assertRaises(ValueError):
            package.examine("README.md", ("/" + "Users" + "/demo/project").encode())
        self.assertTrue(
            package.RUNTIME.isdisjoint(
                {"tests/test_thesis.py", "README.md", "examples/research.yaml"}
            )
        )

    def test_inline_styles(self):
        rule = self.text("p.txt", "正文：段落字号统一为小四，图题样式另行设置。")
        self.assertEqual(
            rules.parse_all({"R1": rule}, "硕士", {})["active"]["body.size_pt"], 12
        )

    def ideas(self, *args):
        with patch.object(
            sys, "argv", ["thesis", "--project", str(self.root), "ideas", *args]
        ):
            thesis.cli()
        return (self.base / "generated/ideas.md").read_text()

    def test_ideas_plan_and_isolation(self):
        source = self.text("notes.txt", "本机材料不得拼入检索式")
        self.start(
            "--source", source, "--title", "本地课题", "--domain", "software-system"
        )
        plan = self.ideas("--init", "--query", "scheduling & load")
        self.assertIn("scholar.google.com/scholar?q=scheduling+%26+load", plan)
        self.assertNotIn("本机材料", plan)
        self.assertNotIn("本地课题", plan.split("scholar.google.com")[1])
        with self.assertRaisesRegex(ValueError, "已有研究设想"):
            self.ideas("--init")
        p = self.base / "ideas.yaml"
        d = thesis.read(p)
        d.update(
            known="仅有调度基线",
            gap="尚无高峰时延记录",
            candidates=[
                dict(
                    id="A",
                    name="模拟突发流量",
                    problem="尾部延迟",
                    mechanism="重放请求",
                    refs=[],
                    cost="测试机",
                    risk="时钟不准",
                    test="固定请求数",
                )
            ],
        )
        p.write_text(thesis.dump(d))
        self.assertIn("模拟突发流量", self.ideas())
        cfg, paths = thesis.load(self.base)
        for task in ("abstract", "results", "methods", "outline", "defense"):
            self.assertNotIn(
                "模拟突发流量", thesis.dump(thesis.context(self.base, cfg, paths, task))
            )
        self.assertFalse(cfg["research"]["items"])
        self.assertFalse(cfg["progress"]["sections"])
        source.write_text("输入发生变化")
        with self.assertRaisesRegex(ValueError, "先 scan"):
            self.ideas()
        thesis.scan(self.base, cfg, paths, True)
        with self.assertRaisesRegex(ValueError, "研究基础变化"):
            self.ideas()

    def test_ideas_offline(self):
        self.start()
        with self.assertRaisesRegex(ValueError, "没有该研究"):
            self.ideas("--init", "--item", "missing")
        with self.assertRaisesRegex(ValueError, "离线模式"):
            self.ideas("--init", "--mode", "offline", "--query", "test")
        self.assertNotIn("https://", self.ideas("--init", "--mode", "offline"))
        d = thesis.read(self.base / "ideas.yaml")
        d["status"] = "completed"
        with self.assertRaises(ValueError):
            thesis.validate("ideas", d)

    def test_ideas_sources(self):
        self.start()
        with self.assertRaisesRegex(ValueError, "指定检索站点"):
            self.ideas("--init", "--mode", "only")
        self.assertNotIn(
            "scholar.google",
            self.ideas(
                "--init", "--mode", "only", "--site", "甲库", "--query", "sample"
            ),
        )
        p = self.base / "ideas.yaml"
        d = thesis.read(p)
        log = dict(
            id="Q",
            stage="discover",
            date="2025-05-01",
            site="乙库",
            query="sample",
            status="blocked",
            note="示例",
        )
        d["search"]["log"].append(log)
        with self.assertRaisesRegex(ValueError, "超出指定"):
            thesis.innovation.verify(d)
        log["site"] = "甲库"
        paper = dict(
            id="L",
            via="Q",
            title="Synthetic fixture",
            credit="Example 2024",
            url="https://example.org/paper",
            level="abstract",
            location="摘要",
            finding="虚构测试",
            limit="仅验证脚本",
        )
        d["sources"].append(paper)
        with self.assertRaisesRegex(ValueError, "命中记录"):
            thesis.innovation.verify(d)
        log["status"] = "found"
        p.write_text(thesis.dump(d))
        self.assertIn("虚构测试", self.ideas())
        d["sources"].append(dict(paper, id="L2"))
        with self.assertRaisesRegex(ValueError, "文献重复"):
            thesis.innovation.verify(d)

    def test_ideas_decision(self):
        self.start("--domain", "engineering-design")
        self.ideas("--init", "--mode", "offline")
        p = self.base / "ideas.yaml"
        d = thesis.read(p)
        a = dict(
            id="A",
            name="应变记录",
            problem="缺少载荷校核",
            mechanism="量测",
            cost="应变计",
            risk="漂移",
            test="静态加载",
            refs=["unknown"],
        )
        b = dict(a, id="B", name="挠度比对", refs=[])
        dec = dict.fromkeys(
            [
                "rationale",
                "hypothesis",
                "overlap",
                "pilot",
                "controls",
                "stop",
                "fit",
                "bridge",
            ],
            "合成样例",
        )
        dec.update(route="combine", selected=["A"])
        d.update(known="设计图", gap="缺少实测", candidates=[a, b], decision=dec)
        with self.assertRaisesRegex(ValueError, "未知文献"):
            thesis.innovation.verify(d)
        a["refs"] = []
        with self.assertRaisesRegex(ValueError, "两项"):
            thesis.innovation.verify(d)
        dec["selected"] = ["A", "B"]
        p.write_text(thesis.dump(d))
        self.assertIn("融合验证", self.ideas())
        dec.update(route="strengthen", selected=[])
        p.write_text(thesis.dump(d))
        self.assertIn("先补证据", self.ideas())

    def test_schema(self):
        with self.assertRaises(ValueError):
            thesis.validate("metrics", {"metrics": [{"mode": "invalid"}], "tables": []})
        for schema in (ROOT / "schemas").glob("*.json"):
            thesis.Draft202012Validator.check_schema(
                thesis.json.loads(schema.read_text())
            )


if __name__ == "__main__":
    unittest.main()
