"""Checks that the skill, the agents, the schema and the packaging agree.

Standard library only. Run from the repository root:

    python3 -m unittest discover -s tests
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILL_DIR = REPO / "skills" / "speckit-review"
SCHEMA = json.loads((REPO / "schema" / "findings.schema.json").read_text(encoding="utf-8"))

TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "null": type(None),
}


def has_type(value, name: str) -> bool:
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, TYPES[name])


def schema_errors(value, schema: dict, where: str = "$") -> list:
    """Validate against the JSON Schema keywords that findings.schema.json uses."""
    known = {"$schema", "$id", "$defs", "$ref", "title", "description", "type", "const", "enum", "pattern",
             "maxLength", "minimum", "maximum", "minItems", "items", "required", "properties"}
    unknown = set(schema) - known
    if unknown:
        return [f"{where}: this test does not know the schema keyword {sorted(unknown)}"]
    if "$ref" in schema:
        return schema_errors(value, SCHEMA["$defs"][schema["$ref"].rsplit("/", 1)[1]], where)
    errors = []
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(has_type(value, name) for name in names):
            return [f"{where}: must be {' or '.join(names)}"]
    if "const" in schema and value != schema["const"]:
        errors.append(f"{where}: must be {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{where}: must be one of {schema['enum']}")
    if isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{where}: must match {schema['pattern']}")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{where}: longer than {schema['maxLength']}")
    if has_type(value, "number"):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{where}: below {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{where}: above {schema['maximum']}")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{where}: needs at least {schema['minItems']} entries")
        if "items" in schema:
            for index, item in enumerate(value):
                errors += schema_errors(item, schema["items"], f"{where}[{index}]")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{where}: missing '{key}'")
        for key, sub in schema.get("properties", {}).items():
            if key in value:
                errors += schema_errors(value[key], sub, f"{where}.{key}")
    return errors


def frontmatter(path: Path):
    text = path.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    assert match, f"{path} has no frontmatter"
    fields = dict(re.findall(r"^([A-Za-z-]+):\s*(.*)$", match.group(1), re.M))
    return fields, match.group(2)


class SkillTest(unittest.TestCase):
    """The skill and the agents must agree with each other."""

    def test_skill_frontmatter(self):
        fields, body = frontmatter(SKILL_DIR / "SKILL.md")
        self.assertEqual(fields["name"], "speckit-review")
        self.assertTrue(fields["description"])
        for reference in re.findall(r"references/([a-z-]+\.md)", body):
            self.assertTrue((SKILL_DIR / "references" / reference).is_file(), reference)

    def test_agents(self):
        agents = {}
        for path in sorted((REPO / "agents").glob("*.md")):
            fields, body = frontmatter(path)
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


class FindingsSchemaTest(unittest.TestCase):
    """references/report.md and schema/findings.schema.json describe one format."""

    def test_report_names_every_value_of_the_schema(self):
        report = (SKILL_DIR / "references" / "report.md").read_text(encoding="utf-8")
        finding = SCHEMA["properties"]["findings"]["items"]["properties"]
        words = finding["severity"]["enum"] + finding["bucket"]["enum"] + SCHEMA["properties"]["verdict"]["enum"]
        for word in words:
            self.assertIn(f"`{word}`", report)

    def test_report_example_is_valid(self):
        report = (SKILL_DIR / "references" / "report.md").read_text(encoding="utf-8")
        blocks = re.findall(r"```json\n(.*?)\n```", report, re.S)
        examples = [json.loads(b) for b in blocks if '"speckit-review/findings@1"' in b]
        self.assertEqual(len(examples), 1)
        self.assertEqual(schema_errors(examples[0], SCHEMA), [])

    def test_the_validator_rejects_a_finding_without_evidence(self):
        report = (SKILL_DIR / "references" / "report.md").read_text(encoding="utf-8")
        blocks = re.findall(r"```json\n(.*?)\n```", report, re.S)
        example = next(json.loads(b) for b in blocks if '"speckit-review/findings@1"' in b)
        example["findings"][0]["evidence"] = []
        example["verdict"] = "fine"
        self.assertEqual(len(schema_errors(example, SCHEMA)), 2)


class NextStepsTest(unittest.TestCase):
    """The next steps must be safe to run in a new session."""

    def setUp(self):
        self.report = (SKILL_DIR / "references" / "report.md").read_text(encoding="utf-8")
        blocks = re.findall(r"```json\n(.*?)\n```", self.report, re.S)
        self.example = next(json.loads(b) for b in blocks if '"speckit-review/findings@1"' in b)

    def test_report_names_every_kind(self):
        kinds = SCHEMA["properties"]["next_steps"]["items"]["properties"]["kind"]["enum"]
        for kind in kinds:
            self.assertIn(f"`{kind}`", self.report)
        self.assertEqual(self.report.count("## Next steps"), 2, "the rules and the report.md template")

    def test_example_steps_are_in_order(self):
        steps = self.example["next_steps"]
        kinds = SCHEMA["properties"]["next_steps"]["items"]["properties"]["kind"]["enum"]
        self.assertEqual([s["step"] for s in steps], list(range(1, len(steps) + 1)))
        order = [kinds.index(s["kind"]) for s in steps]
        self.assertEqual(order, sorted(order))
        ids = {f["id"] for f in self.example["findings"]} | {q["id"] for q in self.example["questions"]}
        for step in steps:
            self.assertLessEqual(set(step["finding_ids"]), ids)

    def test_example_steps_never_regenerate_the_spec_or_plan(self):
        for step in self.example["next_steps"]:
            for command in ("/speckit.specify", "/speckit.plan", "/speckit.constitution"):
                self.assertNotIn(command, step["prompt"] or "")

    def test_apply_prompt_stands_alone(self):
        (apply,) = [s for s in self.example["next_steps"] if s["kind"] == "apply"]
        self.assertRegex(apply["prompt"], r" /\S+/findings\.json", "an absolute run directory")
        self.assertIn(self.example["feature_dir"], apply["prompt"])
        self.assertIn("Commit nothing", apply["prompt"])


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
        fields, body = frontmatter(self.EXTENSION / "commands" / "run.md")
        self.assertTrue(fields["description"])
        self.assertIn("$ARGUMENTS", body)
        self.assertIn("skill://speckit-review", body)
        self.assertLess(len(body.splitlines()), 40, "instructions belong in the skill, not the command")


if __name__ == "__main__":
    unittest.main()
