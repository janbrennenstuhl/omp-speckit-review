"""Tests for evals/eval.py and for the repository's own consistency.

Run from the repository root:  python3 -m unittest discover -s evals/tests -v
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILL_DIR = REPO / "skills" / "speckit-review"
sys.path.insert(0, str(REPO / "evals"))

import eval as harness  # noqa: E402  (the module is named after its command)


def make_case(**overrides):
    case = {
        "schema": "speckit-review/case@1",
        "id": "demo",
        "repo": "https://example.com/acme/demo",
        "head": "a" * 40,
        "base": "b" * 40,
        "feature_dir": "specs/001-demo",
        "split": "dev",
        "control": False,
        "source": {"url": "https://example.com/acme/demo/pull/42#pullrequestreview-777"},
        "expected": [
            {
                "id": "G1", "must": True, "pass": "blast-radius",
                "summary": "The new global rate limit header breaks the export job.",
                "artifact": [{"path": "specs/001-demo/spec.md", "line": 40}],
                "evidence": [{"path": "jobs/export.py", "line": 12}],
                "keywords": ["rate limit", "export"],
                "source": "https://example.com/acme/demo/pull/42#discussion_r1001",
            },
            {
                "id": "G2", "must": False, "pass": "ground-truth",
                "summary": "The example uses `total`, the endpoint returns `count`.",
                "artifact": [{"path": "specs/001-demo/spec.md", "line": 80, "end_line": 84}],
                "evidence": [{"path": "api/openapi.yaml", "line": 300}],
                "keywords": ["total", "count"],
                "source": "https://example.com/acme/demo/pull/42#discussion_r1002",
            },
        ],
    }
    case.update(overrides)
    return case


def make_finding(ident, path, line, evidence_path, text, **extra):
    finding = {
        "id": ident, "pass": "blast-radius", "severity": "major", "bucket": "proposed",
        "title": text, "statement": text,
        "artifact": {"path": path, "line": line},
        "evidence": [{"path": evidence_path, "line": 1}],
    }
    finding.update(extra)
    return finding


def make_doc(findings, questions=None):
    return {
        "schema": "speckit-review/findings@1", "feature_dir": "specs/001-demo", "head": "a" * 40,
        "verdict": "revise", "summary": "s", "findings": findings, "questions": questions or [], "held": [],
    }


class MatchingTest(unittest.TestCase):
    def test_anchor_plus_evidence_matches(self):
        finding = make_finding("F1", "specs/001-demo/spec.md", 42, "jobs/export.py", "something unrelated in words")
        score, parts = harness.score_pair(finding, make_case()["expected"][0])
        self.assertEqual(parts["anchor"], 1.0)
        self.assertEqual(parts["evidence"], 1.0)
        self.assertGreaterEqual(score, harness.MATCH_AT)

    def test_anchor_alone_does_not_match(self):
        finding = make_finding("F1", "specs/001-demo/spec.md", 40, "other/file.py", "a different problem on this line")
        score, _ = harness.score_pair(finding, make_case()["expected"][0])
        self.assertLess(score, harness.MATCH_AT)

    def test_keywords_alone_do_not_match(self):
        finding = make_finding("F1", "specs/001-demo/plan.md", 5, "other/file.py", "rate limit breaks export")
        score, _ = harness.score_pair(finding, make_case()["expected"][0])
        self.assertLess(score, harness.MATCH_AT)

    def test_keywords_match_from_a_word_boundary(self):
        expected = dict(make_case()["expected"][0], keywords=["eta", "export"])
        inside = make_finding("F1", "x.md", 1, "y.py", "the beta flag is exported twice")
        self.assertEqual(harness.score_pair(inside, expected)[1]["keywords"], 0.5)

    def test_an_artifact_is_not_evidence_for_itself(self):
        expected = {"id": "G1", "artifact": [{"path": "specs/001-demo/spec.md", "line": 400}],
                    "evidence": [{"path": "specs/001-demo/spec.md", "line": 380}], "keywords": ["doctype"]}
        neighbour = make_finding("B7", "specs/001-demo/spec.md", 399, "specs/001-demo/spec.md", "full replacement semantics")
        score, parts = harness.score_pair(neighbour, expected)
        self.assertEqual(parts["evidence"], 0.0)
        self.assertLess(score, harness.MATCH_AT)

    def test_must_mention_blocks_a_neighbouring_problem(self):
        """Same line, same evidence file, most keywords, but another problem."""
        expected = {"id": "G1", "artifact": [{"path": "specs/001-demo/spec.md", "line": 40}],
                    "evidence": [{"path": "web/Layout.tsx", "line": 9}],
                    "keywords": ["policy", "image", "blocked"], "must_mention": ["profile picture", "Layout"]}
        other = make_finding("F4", "specs/001-demo/spec.md", 40, "web/Card.tsx",
                             "the image policy means a remote logo is blocked")
        same = make_finding("F1", "specs/001-demo/spec.md", 40, "web/Card.tsx",
                            "the image policy means the profile picture is blocked")
        score, parts = harness.score_pair(other, expected)
        self.assertEqual(parts["must_mention"], 0.0)
        self.assertLess(score, harness.UNCERTAIN_AT)
        self.assertGreaterEqual(harness.score_pair(same, expected)[0], harness.MATCH_AT)
        case = make_case(expected=[dict(expected, must=True, **{"pass": "blast-radius"}, summary="s")])
        result = harness.grade(case, make_doc([other]))
        self.assertEqual(result["missed"], ["G1"])
        self.assertEqual(result["uncertain"], [])      # not a candidate for a second look
        self.assertEqual(result["extras"], ["F4"])     # but still listed, with its title
        bad = dict(case["expected"][0], must_mention=[])
        self.assertTrue(any("must_mention" in e for e in harness.validate_case(make_case(expected=[bad]))[0]))

    def test_a_nearby_line_alone_is_not_uncertain(self):
        case = make_case()
        beside = make_finding("F1", "specs/001-demo/spec.md", 41, "unrelated/file.py", "a different matter")
        worded = make_finding("F2", "specs/001-demo/plan.md", 3, "unrelated/file.py", "the rate limit and the export")
        result = harness.grade(case, make_doc([beside, worded]))
        self.assertEqual(result["uncertain"], [])   # F1: line only. F2: words only, score 0.30
        # Shares the evidence file and one of two keywords (the file name): 0.40.
        shares_file = make_finding("F3", "specs/001-demo/plan.md", 3, "jobs/export.py", "a limit applies")
        result = harness.grade(case, make_doc([shares_file]))
        self.assertEqual([u["finding"] for u in result["uncertain"]], ["F3"])

    def test_matches_carry_the_title_for_confirmation(self):
        case = make_case()
        doc = make_doc([make_finding("F1", "specs/001-demo/spec.md", 41, "jobs/export.py", "rate limit header breaks export")])
        self.assertEqual(harness.grade(case, doc)["matches"][0]["title"], "rate limit header breaks export")

    def test_line_range_and_window(self):
        expected = make_case()["expected"][1]
        near = make_finding("F1", "specs/001-demo/spec.md", 89, "api/openapi.yaml", "x")
        far = make_finding("F2", "specs/001-demo/spec.md", 120, "api/openapi.yaml", "x")
        self.assertEqual(harness.score_pair(near, expected)[1]["anchor"], 1.0)
        self.assertEqual(harness.score_pair(far, expected)[1]["anchor"], harness.SAME_FILE_CREDIT)

    def test_grade_counts_recall_extras_and_questions(self):
        case = make_case()
        doc = make_doc(
            [
                make_finding("F1", "specs/001-demo/spec.md", 41, "jobs/export.py", "rate limit header breaks export"),
                make_finding("F2", "specs/001-demo/tasks.md", 9, "ci/build.yml", "a task needs a tool CI lacks"),
            ],
            questions=[{
                "artifact": {"path": "specs/001-demo/spec.md", "line": 81},
                "question": "Is the field total or count?", "why": "checked both",
            }],
        )
        result = harness.grade(case, doc)
        self.assertEqual(result["found"], {"all": 1, "must": 1, "as_question_only": 1})
        self.assertEqual(result["recall"]["must"], 1.0)
        self.assertEqual(result["recall"]["all"], 0.5)
        self.assertEqual(result["recall"]["with_questions"], 1.0)
        self.assertEqual(result["missed"], ["G2"])
        self.assertEqual(result["extras"], ["F2"])
        self.assertIsNone(result["precision"])
        self.assertEqual(result["format_errors"], [])

    def test_overrides_and_labels(self):
        case = make_case()
        doc = make_doc([
            make_finding("F1", "specs/001-demo/plan.md", 3, "x.py", "worded in a way the matcher cannot see"),
            make_finding("F2", "specs/001-demo/tasks.md", 9, "ci/build.yml", "unsupported"),
        ])
        result = harness.grade(case, doc, overrides={"F1": "G2"}, labels={"F2": "invalid"})
        self.assertEqual(result["missed"], ["G1"])
        self.assertEqual(result["extras"], ["F2"])
        self.assertEqual(result["precision"], 0.5)

    def test_control_case_reports_fixed_items(self):
        case = make_case(control=True, expected=[], forbidden=[make_case()["expected"][0]])
        doc = make_doc([make_finding("F1", "specs/001-demo/spec.md", 40, "jobs/export.py", "rate limit breaks export")])
        result = harness.grade(case, doc)
        self.assertEqual([h["forbidden"] for h in result["forbidden_hits"]], ["G1"])
        self.assertEqual(result["extras"], [])


class AdjudicationTest(unittest.TestCase):
    def test_input_holds_only_what_is_open(self):
        case = make_case()
        doc = make_doc([
            make_finding("F1", "specs/001-demo/spec.md", 41, "jobs/export.py", "rate limit header breaks export"),
            make_finding("F2", "specs/001-demo/plan.md", 9, "api/handlers.py", "the example names a field that does not exist"),
        ])
        pairs = harness.adjudication_input(case, doc, harness.grade(case, doc))
        self.assertEqual([f["id"] for f in pairs["findings"]], ["F2"])
        self.assertEqual([e["id"] for e in pairs["expected"]], ["G2"])
        self.assertEqual(pairs["findings"][0]["artifact"], "specs/001-demo/plan.md:9")


class ValidationTest(unittest.TestCase):
    def test_valid_case(self):
        errors, _ = harness.validate_case(make_case())
        self.assertEqual(errors, [])

    def test_case_errors(self):
        case = make_case(head="abc", split="train")
        case["expected"][0]["artifact"] = []
        errors, _ = harness.validate_case(case)
        self.assertEqual(len(errors), 3)

    def test_draft_case_turns_gaps_into_warnings(self):
        case = make_case(draft=True)
        case["expected"][0].update({"must": None, "pass": None, "verified": False})
        errors, warnings = harness.validate_case(case)
        self.assertEqual(errors, [])
        self.assertGreaterEqual(len(warnings), 3)

    def test_findings_need_evidence(self):
        finding = make_finding("F1", "specs/001-demo/spec.md", 1, "x.py", "t")
        finding["evidence"] = []
        errors = harness.validate_findings(make_doc([finding]))
        self.assertTrue(any("evidence" in e for e in errors))

    def test_all_cases_in_the_repository_are_valid(self):
        paths = sorted((REPO / "evals" / "cases").glob("*/case.json"))
        self.assertTrue(paths, "expected at least one case")
        for path in paths:
            case = harness.load_case(str(path))
            errors, _ = harness.validate_case(case)
            self.assertEqual(errors, [], f"{path}: {errors}")
            self.assertEqual(case["id"], path.parent.name)


class AnchorTest(unittest.TestCase):
    def test_paths_lines_and_quotes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "specs").mkdir()
            (repo / "specs" / "spec.md").write_text(
                "# Title\n\n- **FR-001**: The service MUST return the `total`\n  of all orders.\n", encoding="utf-8")
            (repo / "api.py").write_text("a\nb\nc\n", encoding="utf-8")
            good = make_finding("F1", "specs/spec.md", 3, "api.py", "t")
            good["artifact"]["quote"] = "The service MUST return the total ... all orders."
            held = [{"claim_id": "C1", "evidence": {"path": "api.py", "line": 2}},
                    {"claim_id": "C2", "evidence": {"path": "api.py", "line": 99}},
                    {"claim_id": "C3"}]
            bad_line = make_finding("F2", "specs/spec.md", 99, "api.py", "t")
            bad_path = make_finding("F3", "specs/spec.md", 3, "missing.py", "t")
            bad_quote = make_finding("F4", "specs/spec.md", 3, "api.py", "t")
            bad_quote["artifact"]["quote"] = "The service MUST return nothing at all"
            escape = make_finding("F5", "../outside.md", 1, "api.py", "t")
            doc = make_doc([good, bad_line, bad_path, bad_quote, escape])
            doc["held"] = held
            result = harness.check_anchors(doc, repo)
            self.assertEqual(result["held"], {"entries": 3, "with_valid_evidence": 1, "rate": 0.333})
            self.assertEqual(result["checked"], 5)
            self.assertEqual(result["valid"], 1)
            self.assertEqual({p["finding"] for p in result["problems"]}, {"F2", "F3", "F4", "F5"})


class LeakTest(unittest.TestCase):
    def test_markers_come_from_source_urls(self):
        markers = harness.leak_markers(make_case())
        for expected in ("pull/42", "pulls/42", "1001", "1002", "777", "evals/cases/"):
            self.assertIn(expected, markers)

    def test_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            clean = Path(tmp) / "clean.jsonl"
            dirty = Path(tmp) / "dirty.jsonl"
            clean.write_text('{"text": "read specs/001-demo/spec.md"}', encoding="utf-8")
            dirty.write_text('{"cmd": "gh api repos/acme/demo/pulls/42/comments"}', encoding="utf-8")
            self.assertEqual(harness.scan_for_leaks(make_case(), [clean]), [])
            self.assertEqual(harness.scan_for_leaks(make_case(), [clean, dirty]), ["pulls/42"])


class MineTest(unittest.TestCase):
    COMMENTS = [
        {"id": 1, "path": "specs/001-demo/spec.md", "original_line": 40, "original_commit_id": "c" * 40,
         "user": {"login": "rev", "type": "User"}, "html_url": "https://example.com/pull/42#discussion_r1",
         "body": "This header breaks the export job, see `jobs/export.py:12` and "
                 "https://github.com/acme/demo/blob/abc1234/api/openapi.yaml#L300"},
        {"id": 2, "path": "specs/001-demo/spec.md", "original_start_line": 80, "original_line": 84,
         "original_commit_id": "c" * 40, "user": {"login": "rev", "type": "User"},
         "html_url": "https://example.com/pull/42#discussion_r2", "body": "Wrong field."},
        {"id": 3, "in_reply_to_id": 2, "path": "specs/001-demo/spec.md", "original_commit_id": "c" * 40,
         "user": {"login": "author", "type": "User"}, "body": "Fixed."},
        {"id": 4, "path": "internal/server.go", "original_line": 5, "original_commit_id": "c" * 40,
         "user": {"login": "rev", "type": "User"}, "body": "Code comment, not a spec comment."},
        {"id": 5, "path": "specs/001-demo/spec.md", "original_line": 7, "original_commit_id": "c" * 40,
         "user": {"login": "bot", "type": "Bot"}, "body": "Automated."},
    ]

    def test_parse_back_to_back_pages(self):
        text = json.dumps(self.COMMENTS[:2]) + "\n" + json.dumps(self.COMMENTS[2:])
        self.assertEqual(len(harness.parse_gh_pages(text)), 5)

    def test_draft_case(self):
        cases = harness.draft_cases(self.COMMENTS, "acme/demo", 42, "specs/")
        self.assertEqual(len(cases), 1)
        case = cases[0]
        self.assertTrue(case["draft"])
        self.assertEqual(case["feature_dir"], "specs/001-demo")
        self.assertEqual([e["id"] for e in case["expected"]], ["G1", "G2"])
        self.assertEqual(case["expected"][0]["evidence"],
                         [{"path": "api/openapi.yaml", "line": 300}, {"path": "jobs/export.py", "line": 12}])
        self.assertEqual(case["expected"][1]["artifact"], [{"path": "specs/001-demo/spec.md", "line": 80, "end_line": 84}])
        self.assertEqual(case["expected"][1]["thread"], [{"author": "author", "body": "Fixed."}])
        errors, warnings = harness.validate_case(case)
        self.assertEqual(errors, [])
        self.assertTrue(warnings)


class CheckoutTest(unittest.TestCase):
    def test_prepare_checks_out_head_in_a_worktree(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            (source / "specs" / "001-demo").mkdir(parents=True)
            (source / "specs" / "001-demo" / "spec.md").write_text("# Spec\n", encoding="utf-8")

            def run(*args):
                return subprocess.run(["git", *args], cwd=source, check=True, capture_output=True, text=True).stdout.strip()

            run("init", "-q", "-b", "main")
            run("-c", "user.name=t", "-c", "user.email=t@example.com", "add", ".")
            run("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "spec")
            head = run("rev-parse", "HEAD")
            case = make_case(id="checkout-demo", head=head, base=None, repo="https://example.com/acme/checkout-demo")

            original = harness.CACHE
            harness.CACHE = Path(tmp) / "cache"
            try:
                work = harness.prepare(case, "t1", source=str(source))
                self.assertTrue((work / "specs" / "001-demo" / "spec.md").is_file())
                self.assertEqual(
                    subprocess.run(["git", "rev-parse", "HEAD"], cwd=work, capture_output=True, text=True).stdout.strip(),
                    head)
                harness.release(case, work)
                self.assertFalse(work.exists())
                missing = make_case(id="checkout-demo", head="d" * 40, base=None,
                                    repo="https://example.com/acme/checkout-demo")
                with self.assertRaises(harness.EvalError):
                    harness.prepare(missing, "t2", source=str(source))
            finally:
                harness.CACHE = original


class JudgeStatsTest(unittest.TestCase):
    def write(self, tmp, content):
        path = Path(tmp) / "judge.json"
        path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
        return path

    def test_counts_failures_per_question(self):
        log = {
            "schema": "speckit-review/judge@1", "mode": "full", "concurrency": 2,
            "entries": [
                {"question": "J1", "ids": ["C1"], "ok": True, "answer": {"bool": 0.8}, "ms": 100},
                {"question": "J1", "ids": ["C2"], "ok": True, "answer": {"bool": 0.1}, "ms": 300},
                {"question": "J3", "ids": ["A1"], "ok": False, "error": "timeout", "ms": 3000},
                {"question": "J3", "ids": ["A2"], "error": "timeout"},
                "not an entry",
            ],
            "stopped": ["J3"],
        }
        with tempfile.TemporaryDirectory() as tmp:
            stats = harness.judge_stats(self.write(tmp, log))
        self.assertEqual((stats["sent"], stats["failed"], stats["failure_rate"]), (4, 2, 0.5))
        self.assertEqual(stats["by_question"], {"J1": {"sent": 2, "failed": 0}, "J3": {"sent": 2, "failed": 2}})
        self.assertEqual(stats["median_ms"], 200)
        self.assertEqual((stats["concurrency"], stats["stopped"]), (2, ["J3"]))

    def test_lenient_with_missing_or_broken_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(harness.judge_stats(Path(tmp) / "judge.json"))
            self.assertIn("error", harness.judge_stats(self.write(tmp, "{not json")))
            self.assertIn("error", harness.judge_stats(self.write(tmp, {"entries": "none"})))
            self.assertEqual(harness.judge_stats(self.write(tmp, []))["sent"], 0)


class TraceTest(unittest.TestCase):
    """Each expected item must be traced to the last stage that still had it."""

    def expected(self, ident, line, evidence, keywords):
        return {"id": ident, "must": True, "pass": "ground-truth", "summary": ident,
                "artifact": [{"path": "specs/001-demo/spec.md", "line": line}],
                "evidence": [{"path": evidence, "line": 1}], "keywords": keywords}

    def test_stages(self):
        case = make_case(expected=[
            self.expected("G1", 10, "a.py", ["alpha"]),   # reported
            self.expected("G2", 50, "b.py", ["beta"]),    # dropped by the arbiter
            self.expected("G3", 90, "c.py", ["gamma"]),   # raised by a probe, lost in merging
            self.expected("G4", 130, "d.py", ["delta"]),  # claim held by a verifier
            self.expected("G5", 170, "e.py", ["epsilon"]),  # extracted, never raised
            self.expected("G6", 210, "f.py", ["zeta"]),   # not extracted
            self.expected("G7", 250, "g.py", ["eta"]),    # merged, then missing without a drop record
        ])

        def cand(ident, line, evidence, word):
            return make_finding(ident, "specs/001-demo/spec.md", line, evidence, f"{word} problem")

        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            harness.write_json(run / "claims.json", {"claims": [
                {"id": "C001", "artifact": "spec.md", "line": 10, "type": "as-is"},
                {"id": "C002", "artifact": "spec.md", "line": 50, "type": "delta", "scope": "cross-cutting"},
                {"id": "C003", "artifact": "specs/001-demo/spec.md", "line": 90, "type": "rule"},
                {"id": "C004", "artifact": "spec.md", "line": 131, "type": "as-is"},
                {"id": "C005", "artifact": "spec.md", "line": 168, "end_line": 172, "type": "verification"},
                {"id": "C007", "artifact": "spec.md", "line": 250, "type": "rule"},
                {"id": "C099", "artifact": "plan.md", "line": 210, "type": "as-is"},
            ]})
            harness.write_json(run / "probe-a.json", {
                "candidates": [cand("A1", 10, "a.py", "alpha"), cand("A2", 50, "b.py", "beta"),
                               cand("A3", 90, "c.py", "gamma"), cand("A7", 250, "g.py", "eta")],
                "held": [{"claim_id": "C004"}]})
            harness.write_json(run / "probe-b.json", {"candidates": [], "held": [{"claim_id": "C004"}]})
            merged_a2 = dict(cand("A2", 50, "b.py", "beta"), status="refuted", rebuttal={"result": "refuted"})
            merged_a7 = dict(cand("A7", 250, "g.py", "eta"), status="contested")
            harness.write_json(run / "candidates.json", {"candidates": [merged_a2, merged_a7]})
            doc = make_doc([dict(cand("F1", 10, "a.py", "alpha"))])
            doc["dropped"] = [{"candidate_id": "A2", "reason": "handled at b.py:9"}]
            harness.write_json(run / "findings.json", doc)

            rows = {row["id"]: row for row in harness.trace(case, run)}
            self.assertEqual({k: v["stage"] for k, v in rows.items()}, {
                "G1": "reported",
                "G2": "dropped by the arbiter",
                "G3": "lost in merging",
                "G4": "never raised; claims on these lines marked true",
                "G5": "extracted, never raised",
                "G6": "not extracted",
                "G7": "lost after merging",
            })
            self.assertIn("handled at b.py:9", rows["G2"]["detail"])
            self.assertEqual(rows["G2"]["claims"], ["C002:delta/cross-cutting"])
            self.assertEqual(rows["G4"]["held_by"], ["a", "b"])
            self.assertEqual(harness.main(["trace", "-", str(run)]), 2)  # unknown case: clean error

    def test_a_candidate_counts_for_one_item_only(self):
        """A candidate on a neighbouring line must not be blamed for another item's loss."""
        case = make_case(expected=[
            self.expected("G1", 100, "a.py", ["alpha"]),
            self.expected("G2", 103, "b.py", ["beta"]),   # three lines from G1, never raised
            self.expected("G3", 300, "c.py", ["gamma"]),  # only a weak, line-only candidate
        ])
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            harness.write_json(run / "claims.json", {"claims": [
                {"id": "C1", "artifact": "spec.md", "line": 100, "type": "rule"},
                {"id": "C2", "artifact": "spec.md", "line": 103, "type": "rule"},
                {"id": "C3", "artifact": "spec.md", "line": 300, "type": "rule"}]})
            about_g1 = make_finding("B5", "specs/001-demo/spec.md", 101, "a.py", "alpha problem")
            near_g3 = make_finding("B7", "specs/001-demo/spec.md", 299, "zzz.py", "something else entirely")
            harness.write_json(run / "probe-b.json", {"candidates": [about_g1, near_g3], "held": []})
            harness.write_json(run / "candidates.json", {"candidates": [about_g1, near_g3]})
            doc = make_doc([])
            doc["dropped"] = [{"candidate_id": "B5", "reason": "existing behavior"},
                              {"candidate_id": "B7", "reason": "not a defect"}]
            harness.write_json(run / "findings.json", doc)
            rows = {row["id"]: row for row in harness.trace(case, run)}
        self.assertEqual(rows["G1"]["stage"], "dropped by the arbiter")
        self.assertEqual(rows["G2"]["stage"], "extracted, never raised")
        self.assertEqual(rows["G3"]["stage"], "possibly raised, check by hand")
        self.assertIn("something else entirely", rows["G3"]["detail"])

    def test_content_decides_between_two_items_not_the_line(self):
        """A candidate anchored beside item G2 but about item G1 belongs to G1."""
        g1 = self.expected("G1", 10, "card.tsx", ["catalog", "permission"])
        g2 = self.expected("G2", 200, "suite_test.go", ["visual", "compare"])
        case = make_case(expected=[g1, g2])
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            candidate = make_finding("B5", "specs/001-demo/spec.md", 201, "card.tsx",
                                     "catalog metadata does not make permission-set services visible")
            harness.write_json(run / "probe-b.json", {"candidates": [candidate]})
            doc = make_doc([])
            doc["dropped"] = [{"candidate_id": "B5", "reason": "existing behavior, see Q5"}]
            harness.write_json(run / "findings.json", doc)
            rows = {row["id"]: row for row in harness.trace(case, run)}
        self.assertEqual(rows["G1"]["stage"], "dropped by the arbiter")
        self.assertEqual(rows["G2"]["stage"], "unknown")

    def test_weak_matches_show_their_fate(self):
        case = make_case(expected=[self.expected("G1", 10, "a.py", ["alpha"])])
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            weak = make_finding("B7", "specs/001-demo/spec.md", 11, "other.py", "an unrelated matter")
            harness.write_json(run / "probe-b.json", {"candidates": [weak]})
            doc = make_doc([])
            doc["dropped"] = [{"candidate_id": "B7", "reason": "existing semantics"}]
            harness.write_json(run / "findings.json", doc)
            row = harness.trace(case, run)[0]
        self.assertEqual(row["stage"], "possibly raised, check by hand")
        self.assertIn("an unrelated matter -> dropped: existing semantics", row["detail"])

    def test_candidate_links_show_what_a_candidate_became(self):
        case = make_case(expected=[self.expected("G1", 10, "a.py", ["alpha"])])
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            candidate = make_finding("A1", "specs/001-demo/spec.md", 10, "a.py", "alpha problem")
            harness.write_json(run / "probe-a.json", {"candidates": [candidate]})
            harness.write_json(run / "candidates.json", {"candidates": [dict(candidate, status="contested")]})
            doc = make_doc([], questions=[{"id": "Q5", "question": "Is the extra scope needed?", "why": "open",
                                           "artifact": {"path": "specs/001-demo/plan.md", "line": 3},
                                           "candidate_ids": ["A1"]}])
            harness.write_json(run / "findings.json", doc)
            row = harness.trace(case, run)[0]
        self.assertEqual(row["stage"], "reported in another form")
        self.assertIn("question Q5", row["detail"])

    def test_item_detail_follows_one_item_through_the_stages(self):
        case = make_case(expected=[self.expected("G1", 10, "a.py", ["alpha", "header"])])
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            harness.write_json(run / "claims.json", {"claims": [
                {"id": "C001", "artifact": "spec.md", "line": 10, "type": "delta", "scope": "cross-cutting",
                 "priority": 1, "quote": "Add the alpha header to every response"}]})
            candidate = make_finding("A1", "specs/001-demo/spec.md", 10, "a.py", "alpha header breaks the job")
            harness.write_json(run / "probe-a.json", {
                "candidates": [candidate],
                "questions": [{"artifact": {"path": "specs/001-demo/spec.md", "line": 300}, "question": "unrelated?"}],
                "worksheets": {"consumers": [
                    {"claim_id": "C001", "surface": "alpha header", "consumers": [{"path": "a.py", "effect": "breaks"}]},
                    {"claim_id": "C900", "surface": "something else", "consumers": []}]}})
            harness.write_json(run / "candidates.json", {"candidates": [dict(
                candidate, found_by=["a"], status="contested",
                rebuttal={"result": "narrowed", "statement": "only when the job runs"},
                judge={"support": "partial", "confidence": 0.6})]})
            doc = make_doc([], questions=[{"id": "Q5", "question": "Does the alpha header reach the job?",
                                           "why": "depends on deployment", "candidate_ids": ["A1"],
                                           "artifact": {"path": "specs/001-demo/spec.md", "line": 10}}])
            harness.write_json(run / "findings.json", doc)
            text = "\n".join(harness.item_detail(case, run, "G1"))
            with self.assertRaises(harness.EvalError):
                harness.item_detail(case, run, "G9")
        for expected in ("C001 delta/cross-cutting p1", "candidate A1 (", "worksheet consumers:", "status contested",
                         "rebuttal narrowed: only when the job runs", "judge {", "Q5 question from ['A1']",
                         "depends on deployment"):
            self.assertIn(expected, text)
        self.assertNotIn("unrelated?", text)
        self.assertNotIn("something else", text)

    def test_trace_survives_missing_and_broken_files(self):
        case = make_case()
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "claims.json").write_text("{broken", encoding="utf-8")
            (run / "probe-a.json").write_text("[1, 2]", encoding="utf-8")
            rows = harness.trace(case, run)
            self.assertEqual([row["stage"] for row in rows], ["unknown", "unknown"])


class RunRecordTest(unittest.TestCase):
    def test_grade_reports_unique_held_dropped_and_extras(self):
        case = make_case()
        doc = make_doc([make_finding("F1", "specs/001-demo/tasks.md", 9, "ci/build.yml", "a task needs a missing tool",
                                     provenance={"found_by": ["a", "b"]})])
        doc["held"] = [{"claim_id": "C1"}, {"claim_id": "C1"}, {"claim_id": "C2"}]
        doc["dropped"] = [{"candidate_id": "B9", "reason": "over the limit"}]
        result = harness.grade(case, doc)
        self.assertEqual((result["counts"]["held"], result["counts"]["held_claims"], result["counts"]["dropped"]), (3, 2, 1))
        self.assertEqual(result["extras_detail"][0]["title"], "a task needs a missing tool")
        self.assertEqual(result["extras_detail"][0]["found_by"], ["a", "b"])

    def test_judge_not_used_is_explained(self):
        import contextlib
        import io
        case = make_case()
        with tempfile.TemporaryDirectory() as tmp:
            review = Path(tmp)
            harness.write_json(review / "judge.json", {
                "mode": "off", "concurrency": 2, "off_reason": None,
                "entries": [{"question": "warmup", "ok": False, "error": "connection refused"},
                            {"question": "warmup", "ok": False, "error": "connection refused"}]})
            harness.write_json(review / "run.json", {"degraded": ["judge"],
                                                     "degraded_reasons": {"judge": "warm-up failed"}})
            result = harness.grade(case, make_doc([]))
            harness.attach_run_files(result, review)
            self.assertEqual(result["judge"]["sent"], 0)
            self.assertEqual(result["judge"]["warmup"], {"sent": 2, "failed": 2})
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                harness.print_grade(result)
        self.assertIn("judge   not used: warm-up failed (connection refused)", out.getvalue())
        self.assertIn("judge: warm-up failed", out.getvalue())


class CalibrationTest(unittest.TestCase):
    def test_times_since_batch_start_are_not_reported_as_latency(self):
        entries = [{"question": "J2", "ids": [f"A{i}", f"B{i}"], "ok": True, "answer": {"bool": 0.1}, "ms": 500 * i}
                   for i in range(1, 9)]
        entries += [{"question": "J2", "ids": ["A9", "B9"], "ok": True, "answer": {"bool": 0.1}, "ms": 600}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "judge.json"
            harness.write_json(path, {"entries": entries})
            stats = harness.judge_stats(path)
            self.assertEqual(stats["timing"], "since_batch_start")
            self.assertIsNone(stats["median_ms"])
            self.assertEqual(stats["total_ms"], 4600)  # 4000 for the first batch, 600 for the second
            harness.write_json(path, {"timing": "per_call", "entries": entries})
            self.assertEqual(harness.judge_stats(path)["median_ms"], 2000)

    def test_judge_answers_are_set_beside_the_arbiter(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            harness.write_json(run / "claims.json", {"claims": [
                {"id": f"C{i}", "subject": f"subject {i}", "quote": f"statement {i}"} for i in range(1, 6)]})
            harness.write_json(run / "probe-a.json", {"candidates": [
                {"id": "A1", "title": "kept although judged unrelated", "claim_ids": ["C1"]},
                {"id": "A2", "title": "dropped"}, {"id": "A3", "title": "same as B3"}]})
            harness.write_json(run / "probe-b.json", {"candidates": [{"id": "B3", "title": "same as A3"},
                                                                    {"id": "B4", "title": "another"}]})
            harness.write_json(run / "candidates.json", {"candidates": [
                {"id": "A1"}, {"id": "A2"}, {"id": "A3", "merged_ids": ["A3", "B3"]}, {"id": "B4"}]})
            doc = make_doc([
                dict(make_finding("F1", "s.md", 1, "a.py", "x"), provenance={"candidate_ids": ["A1"]}),
                dict(make_finding("F2", "s.md", 2, "b.py", "y"), provenance={"candidate_ids": ["A3", "B3"]}),
                dict(make_finding("F3", "s.md", 3, "c.py", "z"), provenance={"candidate_ids": ["B4"]})])
            doc["dropped"] = [{"candidate_id": "A2", "reason": "wrong"}]
            harness.write_json(run / "findings.json", doc)

            def j3(cid, choice, supports, unrelated):
                return {"question": "J3", "ids": [cid], "ok": True, "answer": {
                    "choice": choice, "probabilities": {"supports": supports, "unrelated": unrelated}}}
            harness.write_json(run / "judge.json", {"entries": (
                [{"question": "J1", "ids": [f"C{i}"], "ok": True, "answer": {"bool": 0.4 + i / 10}} for i in range(1, 6)]
                + [{"question": "J2", "ids": ["A3", "B3"], "ok": True, "answer": {"bool": 0.2}},
                   {"question": "J2", "ids": ["A1", "B4"], "ok": True, "answer": {"bool": 0.1}}]
                + [j3("A1", "unrelated", 0.05, 0.85), j3("A2", "supports", 0.9, 0.02)])})
            text = "\n".join(harness.judge_calibration(run))
        self.assertIn("5 asked, 5 at or above 0.35", text)
        self.assertIn("the judge separates nothing here", text)
        self.assertIn("C1 [A1] subject 1: statement 1", text)
        self.assertIn("judge says separate (<=0.30)  run ended with: different 1, same 1", text)
        self.assertIn("judge says unrelated  arbiter made it: finding 1", text)
        self.assertIn("judge says supports   arbiter made it: dropped 1", text)
        self.assertIn("1 candidates the judge called unrelated became findings", text)


class SummaryTest(unittest.TestCase):
    def test_summary_aggregates_runs_and_failures(self):
        import contextlib
        import io
        case = make_case()
        good = make_doc([make_finding("F1", "specs/001-demo/spec.md", 41, "jobs/export.py", "rate limit breaks export")])
        with tempfile.TemporaryDirectory() as tmp:
            original = harness.RESULTS
            harness.RESULTS = Path(tmp)
            try:
                harness.write_json(Path(tmp) / "demo" / "dual" / "r1" / "grade.json", harness.grade(case, good))
                harness.write_json(Path(tmp) / "demo" / "dual" / "r2" / "grade.json", harness.grade(case, make_doc([])))
                harness.write_json(Path(tmp) / "demo" / "dual" / "r3" / "grade.json", {"case": "demo", "error": "no findings"})
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    harness.main(["summary"])
            finally:
                harness.RESULTS = original
        row = out.getvalue().splitlines()[-1].split()
        self.assertEqual(row[:4], ["demo", "dual", "3", "1"])
        self.assertIn("50%", out.getvalue())
        self.assertIn("(0-100)", out.getvalue())


class PromptTest(unittest.TestCase):
    def test_prompt_carries_the_arguments(self):
        prompt = harness.build_prompt(make_case(), Path("/tmp/out"), "probes=1")
        self.assertIn("specs/001-demo base=" + "b" * 40 + " probes=1 out=/tmp/out", prompt)
        self.assertNotIn("{{ARGS}}", prompt)


class RepositoryConsistencyTest(unittest.TestCase):
    """The skill, the agents and the harness must agree with each other."""

    @staticmethod
    def frontmatter(path: Path):
        text = path.read_text(encoding="utf-8")
        match = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
        assert match, f"{path} has no frontmatter"
        fields = dict(re.findall(r"^([A-Za-z-]+):\s*(.*)$", match.group(1), re.M))
        return fields, match.group(2)

    def test_skill_frontmatter(self):
        fields, body = self.frontmatter(SKILL_DIR / "SKILL.md")
        self.assertEqual(fields["name"], "speckit-review")
        self.assertTrue(fields["description"])
        for reference in re.findall(r"references/([a-z-]+\.md)", body):
            self.assertTrue((SKILL_DIR / "references" / reference).is_file(), reference)

    def test_agents(self):
        agents = {}
        for path in sorted((REPO / "agents").glob("*.md")):
            fields, body = self.frontmatter(path)
            self.assertEqual(fields["name"], path.stem)
            self.assertTrue(fields["description"])
            self.assertTrue(fields["model"].startswith('"@'), f"{path}: quote role aliases in YAML")
            # omp reads a lone @default (or @task) as "use the lead's model" and
            # drops the role's effort. In a list it is a normal role alias.
            selectors = [s.strip() for s in fields["model"].strip('"').split(",")]
            self.assertGreater(len(selectors), 1, f"{path}: list more than one role (issue #9)")
            agents[path.stem] = body
            for reference in re.findall(r"skill://speckit-review/references/([a-z-]+\.md)", body):
                self.assertTrue((SKILL_DIR / "references" / reference).is_file(), reference)
        self.assertEqual(set(agents), {"spec-claims", "spec-probe-a", "spec-probe-b", "spec-arbiter"})
        self.assertEqual(agents["spec-probe-a"], agents["spec-probe-b"],
                         "the two probes must share one set of instructions; only name and model differ")
        skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        for name in agents:
            self.assertIn(f"`{name}`", skill)

    def test_eval_prompt_does_not_forbid_the_judge(self):
        """'Do not use the network' once made the lead switch the judge off."""
        prompt = (REPO / "evals" / "prompts" / "run.md").read_text(encoding="utf-8").lower()
        self.assertNotIn("do not use the network", prompt)
        self.assertNotIn("offline", prompt)
        self.assertIn("judgebatch", prompt)

    def test_probe_output_example_has_every_worksheet(self):
        passes = (SKILL_DIR / "references" / "passes.md").read_text(encoding="utf-8")
        blocks = [json.loads(b) for b in re.findall(r"```json\n(.*?)\n```", passes, re.S)]
        probe = next(b for b in blocks if b.get("schema") == "speckit-review/probe@1")
        self.assertEqual(sorted(probe["worksheets"]), ["checks", "consumers", "inputs", "open_decisions"])
        for name in probe["worksheets"]:
            self.assertIn(f"| `{name}` |", passes)

    def test_judge_calls_are_paced(self):
        """Every instruction that sends a judge batch must set the concurrency."""
        judge = (SKILL_DIR / "references" / "judge.md").read_text(encoding="utf-8")
        self.assertIn("## Load control", judge)
        self.assertIn("Never call `judgeBatch` without `concurrency`", judge)
        skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        for argument in ("judge=lean|full|off", "judge-concurrency"):
            self.assertIn(argument, skill)
        self.assertIn("Load control", skill)
        match = (REPO / "evals" / "prompts" / "match.md").read_text(encoding="utf-8")
        self.assertIn("concurrency: 1", match)

    def test_vocabulary_matches_the_harness(self):
        report = (SKILL_DIR / "references" / "report.md").read_text(encoding="utf-8")
        for word in harness.SEVERITIES + harness.BUCKETS + harness.VERDICTS:
            self.assertIn(f"`{word}`", report)
        schema = json.loads((REPO / "evals" / "schema" / "findings.schema.json").read_text(encoding="utf-8"))
        finding = schema["properties"]["findings"]["items"]["properties"]
        self.assertEqual(finding["pass"]["enum"], harness.PASSES)
        self.assertEqual(finding["severity"]["enum"], harness.SEVERITIES)
        self.assertEqual(finding["bucket"]["enum"], harness.BUCKETS)
        self.assertEqual(schema["properties"]["verdict"]["enum"], harness.VERDICTS)

    def test_report_example_passes_validation(self):
        report = (SKILL_DIR / "references" / "report.md").read_text(encoding="utf-8")
        blocks = re.findall(r"```json\n(.*?)\n```", report, re.S)
        examples = [json.loads(b) for b in blocks if '"speckit-review/findings@1"' in b]
        self.assertEqual(len(examples), 1)
        self.assertEqual(harness.validate_findings(examples[0]), [])

    def test_skill_examples_do_not_quote_eval_cases(self):
        """Guard against tuning the playbook to the answer key."""
        skill_text = " ".join(
            p.read_text(encoding="utf-8").lower()
            for p in list(SKILL_DIR.rglob("*.md")) + list((REPO / "agents").glob("*.md"))
            + list((REPO / "extension").rglob("*.md")))
        for path in (REPO / "evals" / "cases").glob("*/case.json"):
            case = json.loads(path.read_text(encoding="utf-8"))
            for item in (case.get("expected") or []) + (case.get("forbidden") or []):
                for evidence in harness.as_list(item.get("evidence")):
                    name = Path(evidence["path"]).name.lower()
                    if name in ("spec.md", "plan.md", "tasks.md", "research.md", "constitution.md", "openapi.yaml"):
                        continue
                    self.assertNotIn(name, skill_text, f"skill text names {name} from case {case['id']}")


class PackagingTest(unittest.TestCase):
    """The omp plugin and the Spec Kit extension must stay loadable and in step."""

    EXTENSION = REPO / "extension"

    @staticmethod
    def yaml_scalars(text: str, key: str):
        """Values of `key: "value"` lines. Enough for the flat manifest here; no YAML parser."""
        return re.findall(rf'^\s*-?\s*{key}:\s*"?([^"\n#]*?)"?\s*(?:#.*)?$', text, re.M)

    def test_omp_plugin_manifest(self):
        package = json.loads((REPO / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(package["name"], "omp-speckit-review")
        self.assertRegex(package["version"], r"^\d+\.\d+\.\d+$")
        # omp skips a package without an `omp` (or legacy `pi`) field.
        self.assertIsInstance(package.get("omp"), dict)
        for entry in package["files"]:
            self.assertTrue((REPO / entry).exists(), entry)

    def test_omp_plugin_layout(self):
        # omp discovers skills/<name>/SKILL.md and agents/*.md in a plugin root.
        self.assertEqual([p.name for p in (REPO / "skills").iterdir()], ["speckit-review"])
        # omp also loads these from a plugin root. The Spec Kit command must not
        # become an omp command, and a root plugin.json would hand the skills to
        # another loader.
        for name in ("commands", "hooks", "tools", "rules", "prompts", ".mcp.json", "mcp.json", "plugin.json"):
            self.assertFalse((REPO / name).exists(), f"{name} at the repository root changes what omp loads")

    def test_speckit_extension_manifest(self):
        text = (self.EXTENSION / "extension.yml").read_text(encoding="utf-8")
        self.assertEqual(self.yaml_scalars(text, "schema_version"), ["1.0"])
        (ext_id,) = self.yaml_scalars(text, "id")
        self.assertRegex(ext_id, r"^[a-z0-9-]+$")
        (version,) = self.yaml_scalars(text, "version")
        package = json.loads((REPO / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(version, package["version"], "bump the plugin and the extension together")
        (description,) = [d for d in self.yaml_scalars(text, "description") if "omp plugin" in d]
        self.assertLess(len(description), 200)
        self.assertEqual(self.yaml_scalars(text, "effect"), ["read-only"])
        self.assertTrue(self.yaml_scalars(text, "speckit_version"))

        commands = [n for n in self.yaml_scalars(text, "name") if n.startswith("speckit.")]
        self.assertEqual(commands, [f"speckit.{ext_id}.run"])
        for name in commands:
            self.assertRegex(name, rf"^speckit\.{re.escape(ext_id)}\.[a-z0-9-]+$")
        for path in self.yaml_scalars(text, "file"):
            self.assertTrue((self.EXTENSION / path).is_file(), path)

        hooks = re.search(r"^hooks:\n((?:[ #].*\n|\n)*)", text, re.M).group(1)
        self.assertEqual(re.findall(r"^  ([a-z_]+):", hooks, re.M), ["after_tasks"])
        self.assertEqual(self.yaml_scalars(hooks, "command"), commands)
        self.assertEqual(self.yaml_scalars(hooks, "optional"), ["true"], "the review is too costly to run unasked")
        self.assertEqual(self.yaml_scalars(hooks, "condition"), [], "the command templates skip hooks with a condition")

    def test_speckit_command_is_a_thin_shim(self):
        fields, body = RepositoryConsistencyTest.frontmatter(self.EXTENSION / "commands" / "run.md")
        self.assertTrue(fields["description"])
        self.assertIn("$ARGUMENTS", body)
        self.assertIn("skill://speckit-review", body)
        self.assertLess(len(body.splitlines()), 40, "instructions belong in the skill, not the command")


if __name__ == "__main__":
    unittest.main()
