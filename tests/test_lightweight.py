"""Exercise the installed CLI contract on synthetic shared data and long writing records."""

import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import thesis  # noqa: E402


class LocalProject(unittest.TestCase):
    def command(self, *args):
        argv = ["thesis", "--project", str(self.root), *map(str, args)]
        with (
            patch.object(sys, "argv", argv),
            contextlib.redirect_stdout(io.StringIO()) as out,
        ):
            thesis.cli()
        return out.getvalue()

    def read(self, key):
        return thesis.read(self.base / (key + ".yaml"))

    def write(self, key, data):
        thesis.save(self.base / (key + ".yaml"), thesis.dump(data))

    def view(self, *args):
        return thesis.yaml.safe_load(self.command("context", *args))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.base = self.root / ".thesis"
        self.out = self.base / "generated"
        self.data = self.root / "data.csv"
        self.data.write_text(
            "方案,工况,指标,原值,现值\n合并,普通,延迟,50,47\n合并,突发,延迟,130,143\n调度,普通,延迟,100,63\n",
            encoding="utf-8",
        )
        self.template = self.root / "rules.md"
        self.template.write_text("硕士论文中文摘要600至800字。", encoding="utf-8")
        self.draft = self.root / "draft.md"
        self.draft.write_text("第一章 绪论\n处理请求。\n", encoding="utf-8")
        self.command(
            "init",
            "--degree",
            "硕士",
            "--template",
            self.template,
            "--source",
            self.data,
            "--manuscript",
            self.draft,
        )
        self.write("metrics", thesis.read(ROOT / "examples/metrics.yaml"))
        a, b = [
            dict(
                id=k,
                title=t,
                methods=[t],
                problem="延迟",
                type="software-system",
                sources=["S1"],
                limits=["一次回放"],
                terms=[t],
            )
            for k, t in (("A", "合并"), ("B", "调度"))
        ]
        a["evidence"] = [
            dict(id="E", source="S1", at="row 2", quote="50 | 47", claim="普通负载"),
            dict(id="F", source="S1", at="row 3", quote="130 | 143", claim="突发负载"),
        ]
        self.write("research", dict(items=[a, b], warnings=["不推断因果"]))
        self.write(
            "progress",
            dict(
                sections=[
                    dict(name=k, status="草稿")
                    for k in ("3.2 设置", "3.3 结果", "3.30 其他", "4.1")
                ],
                notes=["跨章记录"],
                outline=[dict(heading=h) for h in ("第三章 合并", "第四章 调度")],
            ),
        )
        self.w = dict(
            questions=[
                dict(id="Q", item="A", problem="变化", sections=["3.3"]),
                dict(id="Q2", item="B", problem="其他", sections=["4.1"]),
            ],
            chapters=[
                dict(
                    section="3.3", question="Q", established=["单次回放"], uses=["3.2"]
                )
            ],
            terms=[
                dict(preferred="延迟", avoid=["迟延"]),
                dict(preferred="调度", items=["B"]),
            ],
            symbols=[
                dict(symbol="t", meaning="耗时", scope="第三章", unit="ms", items=["A"])
            ],
            claims=[
                dict(
                    id="C",
                    question="Q",
                    kind="观测",
                    text="突发负载下延迟上升",
                    evidence=["F"],
                    status="待核",
                    sections=["3.3"],
                ),
                dict(
                    id="D",
                    question="Q",
                    kind="计划",
                    text="未完成扩展",
                    status="待核",
                    sections=["3.30"],
                ),
            ],
        )
        self.write("writing", self.w)
        self.command("scan")

    def test_polish_retains_constraints_and_full_fallback(self):
        small = self.view("polish", "--item", "A")
        legacy = self.view("polish", "--item", "A", "--full")
        for k in ("warnings", "rules", "conflicts"):
            self.assertEqual(small[k], legacy[k])
        self.assertEqual(small["research"], [{"id": "A", "terms": ["合并"]}])
        self.assertEqual(small["writing"]["terms"], self.w["terms"][:1])
        self.assertEqual(small["writing"]["symbols"], self.w["symbols"])
        self.assertIn("check_notice", small)
        self.assertTrue({"sections", "notes", "guide_files"}.isdisjoint(small))
        self.assertIn("evidence", legacy["research"][0])
        self.assertEqual(legacy["notes"], ["跨章记录"])
        self.assertIn("pending", legacy["writing"])
        self.assertLess(len(thesis.dump(small)), 0.4 * len(thesis.dump(legacy)))

    def test_history_growth_does_not_expand_local_edits(self):
        initial = self.command("context", "polish", "--item", "A")
        prog = self.read("progress")
        for i in range(100):
            prog["notes"].append(f"其他章节 {i} " + "历史记录" * 20)
            self.w["chapters"].append(
                dict(section=f"4.{i}", question="Q2", established=["其他过程" * 10])
            )
        self.write("progress", prog)
        self.write("writing", self.w)
        self.command("scan")
        self.assertEqual(initial, self.command("context", "polish", "--item", "A"))
        self.assertLess(
            len(self.command("context", "results", "--section", "3.3")), 3500
        )
        self.assertEqual(len(self.view("review")["writing"]["chapters"]), 101)
        self.assertIn("其他章节 99", self.command("context", "review"))

    def test_section_limits_records_without_cherry_picking(self):
        scoped = self.view("results", "--section", "第3.3节")
        self.assertEqual(
            [x["name"] for x in scoped["sections"]], ["3.2 设置", "3.3 结果"]
        )
        self.assertEqual(scoped["outline"], [{"heading": "第三章 合并"}])
        self.assertEqual([x["id"] for x in scoped["writing"]["pending"]], ["C"])
        self.assertNotIn("未完成扩展", str(scoped))
        self.assertEqual([x["id"] for x in scoped["research"]], ["A"])
        self.assertEqual(len(scoped["research"][0]["evidence"]), 2)
        self.assertEqual(scoped["research"][0]["limits"], ["一次回放"])
        self.assertEqual(scoped["distributions"][0]["declined"], 1)
        self.assertEqual(scoped["non_improvements"][0]["after"], "143")
        self.assertEqual(scoped["best"], self.view("results", "--item", "A")["best"])
        self.assertEqual(
            [
                x["id"]
                for x in self.view("chapter", "--section", "第三章")["writing"][
                    "pending"
                ]
            ],
            ["C", "D"],
        )

    def test_section_uses_claim_and_chapter_links_independently(self):
        self.w["questions"][0].pop("sections")
        self.w["chapters"][0]["section"] = "3.2"
        self.write("writing", self.w)
        self.command("scan")
        for task in (
            "chapter",
            "methods",
            "results",
            "introduction",
            "literature",
            "polish",
        ):
            for name in ("3.2", "３．３ 结果"):
                self.assertEqual(
                    self.view(task, "--section", name)["research"][0]["id"], "A"
                )
        self.assertEqual(
            self.view("methods", "--section", "3.2")["writing"]["pending"], []
        )

    def test_no_silent_ambiguity_or_narrowing_global_checks(self):
        with self.assertRaisesRegex(ValueError, "未关联"):
            self.view("results", "--section", "3.4")
        with self.assertRaisesRegex(ValueError, "不匹配"):
            self.view("results", "--section", "3.3", "--item", "B")
        for task in (
            "review",
            "consistency",
            "format",
            "abstract",
            "revision",
            "defense",
            "citations",
        ):
            with self.assertRaisesRegex(ValueError, "局部"):
                self.view(task, "--section", "3.3")
        self.w["questions"][1]["sections"].append("3.3.1")
        self.write("writing", self.w)
        self.command("scan")
        with self.assertRaisesRegex(ValueError, "多项"):
            self.view("results", "--section", "3.3")
        self.assertEqual(
            self.view("results", "--section", "3.3", "--item", "B")["best"][0][
                "method"
            ],
            "调度",
        )
        with self.assertRaisesRegex(ValueError, "不与"):
            self.view("polish", "--full", "--section", "3.3")

    def test_section_glossary_and_related_sources(self):
        self.w["symbols"].extend(
            dict(symbol=k, meaning=k, scope=scope)
            for k, scope in (
                ("other", "第四章"),
                ("later", "第十一章"),
                ("sibling", "3.30"),
                ("all", "全文"),
                ("mixed", "第三章和第五章"),
            )
        )
        for i in (1, 2):
            self.w.setdefault("literature", []).append(
                dict(
                    id=f"L{i}",
                    title=f"文献{i}",
                    credit="合成记录",
                    theme="实验",
                    level="题录",
                    questions=["Q" if i == 1 else "Q2"],
                    via=f"S{i}",
                )
            )
            self.w.setdefault("searches", []).append(
                dict(
                    id=f"S{i}",
                    site="资料库",
                    query=f"主题{i}",
                    note="示例",
                    date="2026-01-01",
                )
            )
        self.write("writing", self.w)
        self.command("scan")
        for task in ("polish", "results"):
            result = self.view(task, "--section", "3.3")["writing"]
            self.assertEqual(
                [s["symbol"] for s in result["symbols"]], ["t", "all", "mixed"]
            )
        self.assertEqual(len(self.view("polish")["writing"]["symbols"]), 6)
        view = self.view("literature", "--section", "3.3")["writing"]
        self.assertEqual([row["id"] for row in view["literature"]], ["L1"])
        self.assertEqual([row["id"] for row in view["searches"]], ["S1"])
        self.assertEqual(len(self.view("literature")["writing"]["literature"]), 2)

    def test_no_writing_record_is_required(self):
        (self.base / "writing.yaml").unlink()
        self.command("scan")
        self.assertNotIn("writing", self.view("polish"))
        self.assertEqual(len(self.view("review")["research"]), 2)
        with self.assertRaisesRegex(ValueError, "--item"):
            self.view("chapter", "--section", "3.3")
        self.assertEqual(self.view("chapter", "--item", "A")["research"][0]["id"], "A")

    def test_text_only_cli_does_not_import_document_engines(self):
        program = """
import sys
sys.path.insert(0, sys.argv[1])
for name in ('docx','lxml','pdfplumber','openpyxl'):
    sys.modules[name] = None
import thesis
for args in (['scan','--full'], ['context','polish'], ['context','results','--section','3.3']):
    sys.argv = ['thesis','--project',sys.argv[2],*args]
    thesis.cli()
"""
        run = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                program,
                str(ROOT / "scripts"),
                str(self.root),
            ],
            capture_output=True,
        )
        self.assertEqual(run.returncode, 0, run.stderr)

    @contextlib.contextmanager
    def observe(self):
        with contextlib.ExitStack() as stack:
            calls = {
                key: stack.enter_context(
                    patch.object(thesis, key, wraps=getattr(thesis, key))
                )
                for key in (
                    "parse_all",
                    "index_file",
                    "verify_quotes",
                    "calculate",
                    "inspect",
                )
            }
            calls["writing"] = stack.enter_context(
                patch.object(thesis.writing, "inspect", wraps=thesis.writing.inspect)
            )
            yield calls

    def artifacts(self):
        return {
            f.name: f.read_bytes()
            for f in self.out.iterdir()
            if f.name != "last-changes.yaml"
        }

    def test_repeat_reuses_outputs_and_full_scan_agrees(self):
        initial = self.artifacts()
        mtimes = {p.name: p.stat().st_mtime_ns for p in self.out.iterdir()}
        with self.observe() as calls:
            self.command("scan")
            self.assertFalse(any(x.called for x in calls.values()))
        self.assertEqual(
            mtimes, {p.name: p.stat().st_mtime_ns for p in self.out.iterdir()}
        )
        with self.observe() as calls:
            self.command("scan", "--full")
            self.assertTrue(all(x.called for x in calls.values()))
        self.assertEqual(self.artifacts(), initial)

    def test_edit_progress_then_manuscript(self):
        old = self.read("progress")
        old["sections"][1]["status"] = "待修订"
        self.write("progress", old)
        with self.observe() as calls:
            self.command("scan")
            self.assertFalse(any(x.called for x in calls.values()))
        self.assertEqual(
            self.view("results", "--section", "3.3")["sections"][1]["status"], "待修订"
        )
        self.draft.write_text("第一章 绪论\n响应迟延的问题。\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "先 scan"):
            self.view("polish")
        with self.observe() as calls:
            self.command("scan")
        self.assertEqual(
            {k for k, v in calls.items() if v.called}, {"inspect", "writing"}
        )
        self.assertEqual(
            self.view("consistency")["writing"]["term_hits"][0]["alias"], "迟延"
        )
        self.assertIn("响应迟延", self.draft.read_text(encoding="utf-8"))

    def test_study_change_requires_review_and_invalidates_claim(self):
        claim = self.w["claims"][0]
        claim.update(
            status="已核",
            checked=self.view("consistency")["writing"]["verification"][0][
                "review_token"
            ],
        )
        self.write("writing", self.w)
        self.command("scan")
        self.assertEqual(
            self.view("results", "--section", "3.3")["writing"]["checked_claims"][0][
                "id"
            ],
            "C",
        )
        # The quote still exists, but data on the same sheet changed.
        self.data.write_text(
            self.data.read_text(encoding="utf-8").replace("100,63", "100,60"),
            encoding="utf-8",
        )
        for args in ([], ["--full"]):
            with self.assertRaisesRegex(ValueError, "accept-changes"):
                self.command("scan", *args)
        self.assertEqual(self.read("generated/pending-changes")["sources"], ["S1"])
        with self.observe() as calls:
            self.command("scan", "--accept-changes")
        self.assertEqual(calls["index_file"].call_args_list[0].args[0], self.data)
        self.assertEqual(calls["index_file"].call_count, 1)
        calls["parse_all"].assert_not_called()
        calls["verify_quotes"].assert_called_once()
        calls["calculate"].assert_called_once()
        self.assertFalse(
            self.view("results", "--section", "3.3")["writing"]["checked_claims"]
        )
        self.assertEqual(
            float(self.view("results", "--item", "B")["best"][0]["improvement"]), 40
        )

    def test_template_and_degree_recheck_without_recalculating_studies(self):
        self.template.write_text("硕士论文中文摘要300至500字。", encoding="utf-8")
        with self.observe() as calls:
            self.command("scan", "--accept-changes")
        self.assertEqual(calls["index_file"].call_count, 1)
        calls["parse_all"].assert_called_once()
        calls["inspect"].assert_called_once()
        calls["calculate"].assert_not_called()
        calls["writing"].assert_not_called()
        self.assertEqual(
            self.view("abstract")["rules"]["abstract.zh.length"], [300, 500]
        )
        proj = self.read("project")
        proj["degree"] = "博士"
        self.write("project", proj)
        self.command("scan")
        self.assertNotIn("abstract.zh.length", self.view("abstract")["rules"])

    def test_column_changes_and_quote_changes_are_not_cache_hits(self):
        metrics = self.read("metrics")
        metrics["metrics"][0]["direction"] = "max"
        self.write("metrics", metrics)
        self.command("scan")
        self.assertEqual(
            self.view("results", "--item", "A")["best"][0]["scenario"], "突发"
        )
        data = self.read("research")
        data["items"][0]["evidence"][0]["quote"] = "50 | 49"
        self.write("research", data)
        with self.assertRaisesRegex(ValueError, "未找到证据"):
            self.command("scan")
        with self.assertRaisesRegex(ValueError, "先 scan"):
            self.view("results")

    def test_modified_outputs_are_rejected_and_rebuilt(self):
        initial = self.artifacts()
        for name in (
            "comparisons.tsv",
            "summary.yaml",
            "school-rules.yaml",
            "consistency.yaml",
            "audit.yaml",
            "index.yaml",
        ):
            with self.subTest(name=name):
                (self.out / name).write_text("corrupt", encoding="utf-8")
                if name != "index.yaml":
                    with self.assertRaisesRegex(ValueError, "先 scan"):
                        self.view("review")
                self.command("scan")
                self.assertEqual(self.artifacts(), initial)

    def test_pre_cache_projects_and_parser_upgrades(self):
        original = self.read("generated/snapshot")
        legacy = {k: v for k, v in original.items() if k not in ("outputs", "cache")}
        self.write("generated/snapshot", legacy)
        with self.assertRaisesRegex(ValueError, "先 scan"):
            self.view("polish")
        with self.observe() as calls:
            self.command("scan")
            self.assertTrue(all(c.called for c in calls.values()))
        self.assertEqual(self.read("generated/snapshot"), original)
        with (
            patch.object(thesis, "parser_versions", return_value={"pdf": "changed"}),
            self.observe() as calls,
        ):
            self.command("scan")
            self.assertTrue(all(c.called for c in calls.values()))

    def test_generated_link_cannot_redirect_reads_or_writes(self):
        import os

        if os.name == "nt":
            self.skipTest("symlink privilege varies on Windows")
        path = self.out / "summary.yaml"
        path.unlink()
        before = self.draft.read_bytes()
        path.symlink_to(self.draft)
        with self.assertRaisesRegex(ValueError, "先 scan"):
            self.view("results")
        with self.assertRaisesRegex(ValueError, "符号链接"):
            self.command("scan")
        self.assertEqual(before, self.draft.read_bytes())
