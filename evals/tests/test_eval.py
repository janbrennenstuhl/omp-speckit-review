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
            bad_line = make_finding("F2", "specs/spec.md", 99, "api.py", "t")
            bad_path = make_finding("F3", "specs/spec.md", 3, "missing.py", "t")
            bad_quote = make_finding("F4", "specs/spec.md", 3, "api.py", "t")
            bad_quote["artifact"]["quote"] = "The service MUST return nothing at all"
            escape = make_finding("F5", "../outside.md", 1, "api.py", "t")
            result = harness.check_anchors(make_doc([good, bad_line, bad_path, bad_quote, escape]), repo)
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
            agents[path.stem] = body
            for reference in re.findall(r"skill://speckit-review/references/([a-z-]+\.md)", body):
                self.assertTrue((SKILL_DIR / "references" / reference).is_file(), reference)
        self.assertEqual(set(agents), {"spec-claims", "spec-probe-a", "spec-probe-b", "spec-arbiter"})
        self.assertEqual(agents["spec-probe-a"], agents["spec-probe-b"],
                         "the two probes must share one set of instructions; only name and model differ")
        skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        for name in agents:
            self.assertIn(f"`{name}`", skill)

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
        self.assertEqual(package["name"], "speckit-review")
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
