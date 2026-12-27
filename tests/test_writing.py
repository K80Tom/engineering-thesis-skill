"""End-to-end regression projects. No network, personal files or model calls."""

import contextlib
import io
import shutil
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from docx import Document
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import audit
import evidence
import innovation
import materials
import rules
import thesis


class WritingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.base = self.root / ".thesis"

    def file(self, name, content):
        p = self.root / name
        p.write_text(content, encoding="utf-8")
        return p

    def command(self, *args):
        with patch.object(
            sys, "argv", ["thesis", "--project", str(self.root), *map(str, args)]
        ):
            with contextlib.redirect_stdout(io.StringIO()) as stream:
                thesis.cli()
        return stream.getvalue()

    def set_config(self, name, data):
        (self.base / (name + ".yaml")).write_text(thesis.dump(data), encoding="utf-8")

    def ctx(self, name, item=None):
        return thesis.context(self.base, *thesis.load(self.base), name, item)

    def example(self):
        p = self.root / "data.csv"
        shutil.copy(ROOT / "examples/measurements.csv", p)
        doc = self.file("draft.md", "# 绪论\n响应迟延影响性能。\n")
        self.command("init", "--source", p, "--goal", 35000, "--manuscript", doc)
        study = thesis.read(ROOT / "examples/research.yaml")
        study["items"][0]["evidence"][0].update(id="E1", quote="50 | 40")
        self.set_config("research", study)
        self.set_config("metrics", thesis.read(ROOT / "examples/metrics.yaml"))
        self.command("scan")
        self.command("writing", "--init")
        sample = (
            (ROOT / "references/consistency.md")
            .read_text()
            .split("```yaml")[1]
            .split("```")[0]
        )
        return thesis.yaml.safe_load(sample)

    def shared(self, named=True):
        p = self.file(
            "data.csv",
            "研究,方案,工况,指标,原值,现值\nA,合并,普通,延迟,50,47\n"
            "A,合并,突发,延迟,130,143\nB,调度,普通,延迟,100,63\n"
            "B,调度,突发,延迟,100,100\n",
        )
        self.command("init", "--source", p)
        works = [
            dict(
                id=k,
                title="研究" + k,
                methods=[name] if named else [],
                sources=["S1"],
                type="software-system",
                problem="延迟",
            )
            for k, name in zip("AB", ["合并", "调度"])
        ]
        self.set_config("research", {"items": works, "warnings": []})
        metrics = thesis.read(ROOT / "examples/metrics.yaml")
        self.set_config("metrics", metrics)
        self.command("scan")
        return metrics

    def test_shared_file_exact_legacy_label(self):
        self.shared()
        for task in (
            "results",
            "abstract",
            "chapter",
            "defense",
            "ideas",
            "review",
            "conclusion",
        ):
            ctx = self.ctx(task, "A")
            self.assertEqual([x["method"] for x in ctx["best"]], ["合并"])
            self.assertEqual(ctx["non_improvement_count"], 1)
            self.assertEqual(Decimal(ctx["distributions"][0]["maximum"]), 6)
            self.assertEqual(Decimal(ctx["distributions"][0]["minimum"]), -10)
        b = self.ctx("results", "B")["distributions"][0]
        self.assertEqual(
            (b["count"], b["improved"], b["tied"], b["declined"]), (2, 1, 1, 0)
        )
        self.assertEqual(Decimal(b["median"]), Decimal("18.5"))

    def test_unresolved_is_withheld_then_row_binding(self):
        m = self.shared(False)
        c = self.ctx("results", "A")
        self.assertEqual(
            (c["unassigned_count"], c["best"], c["distributions"]), (4, [], [])
        )
        self.assertIn("调度", (self.base / "generated/comparisons.tsv").read_text())
        m["tables"][0]["columns"]["item"] = "研究"
        self.set_config("metrics", m)
        self.command("scan")
        self.assertEqual(
            self.ctx("results", "A")["non_improvements"][0]["method"], "合并"
        )
        self.assertEqual(self.ctx("results", "B")["best"][0]["method"], "调度")
        m["tables"][0]["item"] = "B"
        self.set_config("metrics", m)
        with self.assertRaisesRegex(ValueError, "重复"):
            self.command("scan")

    def test_table_binding_validated(self):
        m = self.shared(False)
        m["tables"][0]["item"] = "unknown"
        self.set_config("metrics", m)
        with self.assertRaisesRegex(ValueError, "研究 ID"):
            self.command("scan")

    def test_excel_percentage_formats(self):
        p = self.root / "data.xlsx"
        metrics = thesis.read(ROOT / "examples/metrics.yaml")
        metrics["tables"][0].update(sheet="实验")
        m = metrics["metrics"][0]
        m.update(name="准确率", unit="%", mode="percentage_point", direction="max")

        def compute(a, b, f, g):
            book = Workbook()
            s = book.active
            s.title = "实验"
            s.append(["工况", "方案", "指标", "原值", "现值"])
            s.append(["X", "T", "准确率", a, b])
            s["D2"].number_format = f
            s["E2"].number_format = g
            book.save(p)
            book.close()
            return Decimal(evidence.calculate({"S1": p}, metrics)[0]["delta"])

        self.assertEqual(compute(0.8, 0.85, "0.0%", "0.00%"), 5)
        self.assertEqual(compute(80, 85, "General", "General"), 5)
        self.assertEqual(compute("80%", "85％", "General", "General"), 5)
        self.assertEqual(compute(0.8, 0.85, '0.0"%"', r"0.0\%"), Decimal("0.05"))
        with self.assertRaisesRegex(ValueError, "不一致"):
            compute(0.8, 85, "0.0%", "General")
        m["input_scale"] = "fraction"
        self.assertEqual(compute(0.8, 0.85, "General", "General"), 5)
        m["input_scale"] = "percent"
        with self.assertRaisesRegex(ValueError, "冲突"):
            compute(0.8, 0.85, "0%", "0%")

    def test_rounding_only_when_declared(self):
        m = dict(name="延迟", unit="ms", direction="min", mode="relative_percent")
        args = ({"source": "S1"}, "row 2", "", "", "A", "X", m, "30", "20")
        with self.assertRaises(ValueError):
            evidence.entry(*args, reported="-33.33")
        m["reported_decimals"] = 2
        self.assertTrue(evidence.entry(*args, reported="-33.33%")["reported_checked"])
        with self.assertRaises(ValueError):
            evidence.entry(*args, reported="-33.32")

    def test_negative_and_exceptions(self):
        p = self.file(
            "r.txt",
            "一级标题：小三号黑体，不加粗。\n论文不得双面印刷。\n正文中不得使用三线表。\n"
            "参考文献序号不使用上角标。\n除送审版外，论文使用双面印刷。",
        )
        r = rules.parse_all({"R1": p}, "硕士", {})
        self.assertFalse(r["active"]["heading.1.bold"])
        self.assertEqual(r["active"]["heading.1.size_pt"], 15)
        self.assertTrue(
            {"pages.print", "tables.style", "references.mark"}.isdisjoint(r["active"])
        )
        self.assertGreaterEqual(len(r["issues"]), 4)

    def test_scoped_degree_and_bounds(self):
        p = self.file(
            "r.txt",
            "专业学位硕士论文中文摘要600至800字。\n"
            "学术型硕士论文中文摘要不少于400字。\n学术型硕士论文中文摘要不超过700字。",
        )
        for kind, expected in [("专业型", [600, 800]), ("学术型", [400, 700])]:
            r = rules.parse_all({"R1": p}, "硕士", {}, kind)
            self.assertEqual(r["active"]["abstract.zh.length"], expected)
        self.assertFalse(rules.parse_all({"R1": p}, "硕士", {})["active"])

    def test_manual_evidence_changed(self):
        p = self.file("r.txt", "中文摘要600至800字。")
        d = {
            "abstract.zh.length": dict(
                value=[600, 800],
                basis="R1 L1",
                source_hashes={"R1": materials.fingerprint(p)},
            )
        }
        thesis.validate("decisions", d)
        p.write_text("中文摘要400至500字。")
        result = rules.parse_all({"R1": p}, "硕士", d)
        self.assertFalse(result["active"])
        self.assertIn("abstract.zh.length", result["conflicts"])

    def test_legacy_decision_cannot_hide_new_rules(self):
        p = self.file("r.txt", "中文摘要600至800字。")
        self.command("init", "--template", p)
        self.set_config(
            "decisions", {"abstract.zh.length": dict(value=[600, 800], basis="R1 L1")}
        )
        self.command("scan")
        p.write_text("中文摘要400至500字。")
        self.command("scan", "--accept-changes")
        self.command("scan")
        self.assertNotIn("abstract.zh.length", self.ctx("abstract")["rules"])
        self.assertIn("abstract.zh.length", self.ctx("abstract")["conflicts"])

    def test_two_questions_different_evidence(self):
        self.shared()
        study = thesis.read(self.base / "research.yaml")
        study["items"][1]["evidence"] = [
            dict(id="EB", source="S1", at="row 4", quote="调度", claim="B")
        ]
        self.set_config("research", study)
        self.set_config(
            "writing",
            dict(
                questions=[dict(id="Q", item="A", problem="延迟")],
                claims=[
                    dict(
                        id="C",
                        question="Q",
                        text="结论",
                        status="待核",
                        kind="观测",
                        evidence=["EB"],
                        sections=["3.3"],
                    )
                ],
            ),
        )
        with self.assertRaisesRegex(ValueError, "另一项研究"):
            self.command("scan")

    def test_template_default_with_specific_exceptions(self):
        p = self.file(
            "r.txt",
            "正文：除标题、图题之外，正文文字均采用小四号字。\n"
            "字距和行距：除特殊说明外，全文一律采用无网格、1.2倍行距。",
        )
        r = rules.parse_all({"R1": p}, "硕士", {})
        self.assertEqual(
            r["active"],
            {"body.size_pt": 12, "body.grid": False, "body.line_spacing": 1.2},
        )

    def test_reference_order_and_duplicates(self):
        template = self.file("template.txt", "参考文献按首次出现顺序排列。")
        rule = rules.parse_all({"R1": template}, "硕士", {})["active"]
        self.assertEqual(rule["references.order"], "首次引用顺序")
        p = self.file(
            "draft.md",
            "第一章 绪论\n甲[2]，乙［1，3–4］，丙[2]。\n参考文献\n"
            "[1] A doi:10.1234/ABC.\n[2] B https://doi.org/10.1234/abc\n[3] C\n[4] C",
        )
        r = audit.inspect(p, {"references.order": "首次引用顺序"}, {})["citations"]
        self.assertEqual(r["first_appearance"], [2, 1, 3, 4])
        self.assertEqual(r["out_of_order"][0], dict(at="L2", expected=1, found=2))
        self.assertEqual(r["duplicate_doi"]["10.1234/abc"], [1, 2])
        self.assertEqual(r["same_entry"], [[3, 4]])
        self.assertNotIn("out_of_order", audit.inspect(p, {}, {})["citations"])

    def test_chapter_planning_preserves_user_and_manuscript(self):
        self.shared()
        cfg, _ = thesis.load(self.base)
        self.assertEqual(len(thesis.plan(cfg)), 5)
        original = {"chapters": [{"heading": "A"}, {"heading": "B"}]}
        self.assertEqual([r["heading"] for r in thesis.plan(cfg, original)], ["A", "B"])
        cfg["progress"]["outline"] = [dict(heading="保留", han=500, status="已确认")]
        self.assertEqual(thesis.plan(cfg, original), cfg["progress"]["outline"])

    def test_guide_example_and_claim_lifecycle(self):
        w = self.example()
        with self.assertRaisesRegex(ValueError, "已存在"):
            self.command("writing", "--init")
        self.set_config("writing", w)
        with self.assertRaisesRegex(ValueError, "先 scan"):
            self.ctx("consistency")
        self.command("scan")
        view = self.ctx("consistency", "queue")["writing"]
        self.assertEqual(view["term_hits"][0]["at"], "L2")
        self.assertEqual(len(view["needs_review"]), 1)
        self.assertFalse(self.ctx("abstract")["writing"]["checked_claims"])
        claim = w["claims"][0]
        claim.update(status="已核", checked=view["verification"][0]["review_token"])
        self.set_config("writing", w)
        self.command("scan")
        self.assertEqual(
            self.ctx("abstract")["writing"]["checked_claims"][0]["id"], "C1"
        )
        self.assertNotIn("revisions", self.ctx("abstract")["writing"])
        self.assertEqual(self.ctx("revision")["writing"]["revisions"][0]["id"], "R1")
        claim["text"] = "延迟完全消失"
        self.set_config("writing", w)
        self.command("scan")
        ctx = self.ctx("results")["writing"]
        self.assertFalse(ctx["checked_claims"])
        self.assertNotIn("完全消失", str(ctx))
        self.assertIn("变化", ctx["pending"][0]["reason"])

    def test_changed_data_invalidates_check_even_when_quote_remains(self):
        w = self.example()
        self.set_config("writing", w)
        self.command("scan")
        c = w["claims"][0]
        c.update(
            status="已核",
            checked=self.ctx("consistency")["writing"]["verification"][0][
                "review_token"
            ],
        )
        self.set_config("writing", w)
        self.command("scan")
        p = self.root / "data.csv"
        p.write_text(p.read_text().replace("25,20", "25,22"))
        self.command("scan", "--accept-changes")
        self.assertFalse(self.ctx("conclusion")["writing"]["checked_claims"])

    def test_cross_item_claim_and_invalid_revision(self):
        w = self.example()
        w["claims"][0]["evidence"] = ["missing"]
        self.set_config("writing", w)
        with self.assertRaisesRegex(ValueError, "证据或文献"):
            self.command("scan")
        w["claims"][0]["evidence"] = ["E1"]
        w["revisions"][0]["status"] = "已核验"
        self.set_config("writing", w)
        with self.assertRaisesRegex(ValueError, "回读"):
            self.command("scan")

    def test_literature_and_unverified_plan_isolation(self):
        w = self.example()
        w["literature"] = [
            dict(
                id=k,
                title="示例",
                credit="合成记录",
                theme="延迟",
                level="题录",
                questions=["Q1"],
            )
            for k in ("L1", "L2")
        ]
        w["claims"][0].update(refs=["L1"], evidence=[])
        w["claims"].append(
            dict(
                id="C2",
                question="Q1",
                text="未来方案测试",
                kind="计划",
                status="已核",
                sections=["5.2"],
            )
        )
        w["symbols"].append(dict(symbol="t", meaning="时间步长", scope="第三章"))
        self.set_config("writing", w)
        self.command("scan")
        view = self.ctx("consistency")["writing"]
        self.assertEqual(len(view["warnings"]), 2)
        self.assertIn("阅读记录", view["pending"][0]["reason"])
        self.assertEqual(
            len(self.ctx("literature", "queue")["writing"]["literature"]), 2
        )
        self.assertNotIn("未来方案测试", str(self.ctx("abstract")))
        self.assertNotIn("writing", self.ctx("ideas"))

    def test_comments_read_only(self):
        p = self.root / "draft.docx"
        doc = Document()
        para = doc.add_paragraph("测试段落")
        if hasattr(doc, "add_comment"):
            doc.add_comment(para.runs[0], text="范围过宽", author="test")
        doc.save(p)
        if not hasattr(doc, "add_comment"):
            with ZipFile(p, "a") as z:
                z.writestr(
                    "word/comments.xml",
                    '<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:comment w:id="1"><w:t>范围过宽</w:t></w:comment></w:comments>',
                )
        old = p.read_bytes()
        self.command("init", "--manuscript", p)
        feedback = self.ctx("revision")["feedback"]
        self.assertEqual(feedback["comments"][0]["request"], "范围过宽")
        if hasattr(doc, "add_comment"):
            self.assertEqual(feedback["comments"][0]["at"], "P1")
        self.assertNotIn("feedback", self.ctx("methods"))
        self.assertEqual(old, p.read_bytes())

    def test_idea_comparison_requires_matching_paper(self):
        self.command("init")
        self.command("ideas", "--init")
        d = thesis.read(self.base / "ideas.yaml")
        d["search"]["log"] = [
            dict(
                id="Q",
                stage="check",
                site="test",
                date="2025-01-01",
                query="example",
                status="found",
                note="fixture",
            )
        ]
        d["sources"] = [
            dict(
                id="L1",
                via="Q",
                title="example",
                credit="test",
                level="abstract",
                url="https://example.org/paper",
                location="摘要",
                finding="X",
                limit="Y",
            )
        ]
        d.update(
            known="X",
            gap="Y",
            candidates=[
                dict(
                    id="A",
                    name="试验",
                    problem="X",
                    mechanism="Y",
                    refs=["L1"],
                    cost="低",
                    risk="高",
                    test="对照",
                )
            ],
        )
        c = dict.fromkeys(
            "problem signal mechanism target scope evidence difference uncertainty".split(),
            "示例",
        )
        c.update(candidate="A", paper="L1", check="Q")
        d["comparisons"] = [c]
        self.set_config("ideas", d)
        self.command("ideas")
        self.assertIn(
            "不能排除技术重合", (self.base / "generated/ideas.md").read_text()
        )
        c["paper"] = "unknown"
        with self.assertRaisesRegex(ValueError, "候选已引用"):
            innovation.verify(d)


if __name__ == "__main__":
    unittest.main()
