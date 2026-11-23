# omp-speckit-review: agent context

This repository is an oh-my-pi (omp) plugin: a review skill, a feedback skill and
four omp agent definitions. It also holds a Spec Kit extension that triggers the
review, and an eval harness. Read `README.md` for what it does and
`docs/design.md` for why.

## Layout

| Path | Content | Rule |
|---|---|---|
| `package.json` | omp plugin manifest | Keep the `omp` field. Same version as `extension/extension.yml` |
| `skills/speckit-review/SKILL.md` | The lead's playbook | Keep it short; detail belongs in `references/` |
| `skills/speckit-review/references/` | `claims.md`, `passes.md`, `judge.md`, `report.md` | The single source of the instructions |
| `skills/speckit-review-feedback/SKILL.md` | Per-finding feedback into `feedback.json` | Writes only into the run directory. The `review-feedback@1` format is shared with omp-branch-review and the eval harness |
| `agents/` | Thin omp agent definitions | Name, role and a few lines; no instructions that belong in a reference |
| `extension/` | Spec Kit extension: `extension.yml`, `commands/run.md` | The command only calls the skill. The hook stays optional |
| `config/roles.example.yml` | Example model roles | Placeholders only, never a real model ID |
| `README.md`, `docs/` | User documentation: installation, Spec Kit, models, usage, how it works, status, design | Written for users. Contributor notes go in `CONTRIBUTING.md` and here |
| `evals/eval.py` | The harness | Python 3.9+, standard library only |
| `evals/cases/` | Pinned cases with expected findings | Every item verified against the repository at `head` |

## Rules

1. **Never tune the skill to an eval case.** Do not put a case's file names,
   identifiers or wording into the skill or the agents. Examples in the skill
   must be generic. A test enforces part of this.
2. **Roles, not models.** No model ID in the skill, the agents or committed
   config. Only the user docs (`README.md`, `docs/models.md`) name models, as
   recommendations, and they must say what was not measured.
3. **The two probe agents are identical** apart from `name`, `description`
   and `model`. Change both together.
4. **One vocabulary.** Passes, severities, buckets and verdicts are defined in
   `references/report.md`, `evals/schema/findings.schema.json` and
   `evals/eval.py`. Change all three together.
5. **State what was not verified.** When you confirm or disprove an item in
   `docs/status.md`, update that page.
6. Write documentation in plain, short sentences. Write "Spec Kit" and
   "oh-my-pi (omp)" in prose; keep ids such as `spec-kit` as they are.
7. **Keep the repository root a clean plugin root.** omp loads `commands/`,
   `hooks/`, `tools/`, `rules/`, `prompts/` and `.mcp.json` from it, and a
   root `plugin.json` changes which loader reads the skills. Do not add them
   there. A test enforces this.

## Checks

Run before every commit:

```sh
python3 -m unittest discover -s evals/tests
python3 evals/eval.py validate
bash -n install.sh
```
