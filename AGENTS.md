# omp-speckit-review: agent context

This repository is an oh-my-pi (omp) plugin: two skills (`speckit-review` and
`speckit-remediate`) and four omp agent definitions. It also holds a Spec Kit
extension that triggers both skills. Read `README.md` for what it does and
`docs/design.md` for why.

## Layout

| Path | Content | Rule |
|---|---|---|
| `package.json` | omp plugin manifest | Keep the `omp` field. Same version as `extension/extension.yml` |
| `skills/speckit-review/SKILL.md` | The lead's playbook | Keep it short; detail belongs in `references/` |
| `skills/speckit-review/references/` | `claims.md`, `passes.md`, `judge.md`, `report.md` | The single source of the instructions |
| `skills/speckit-remediate/SKILL.md` | Companion remediation skill | Edits only feature artifacts inside `feature_dir` |
| `agents/` | Thin omp agent definitions | Name, role and a few lines; no instructions that belong in a reference. `bash` and `write` are for Git and the run directory only |
| `extension/` | Spec Kit extension: `extension.yml`, `commands/run.md`, `commands/remediate.md` | Each command only calls its skill. The hook stays optional |
| `config/roles.example.yml` | Example model roles | Placeholders only, never a real model ID |
| `README.md`, `docs/` | User documentation: installation, Spec Kit, models, usage, how it works, status, design | Written for users. Contributor notes go in `CONTRIBUTING.md` and here |
| `schema/findings.schema.json` | The format of `findings.json` | Same vocabulary as `references/report.md` |
| `tests/` | Checks that the skill, the agents, the schema and the manifests agree | Python standard library only |

## Rules

1. **Never tune the skill to one feature or one repository.** Do not put the
   file names, identifiers or wording of a feature you tested on into the
   skill or the agents. Examples in the skill must be generic.
2. **Roles, not models.** No model ID in the skill, the agents or committed
   config. Only the user docs (`README.md`, `docs/models.md`) name models, as
   recommendations, and they must say what was not measured.
3. **The two probe agents are identical** apart from `name`, `description`
   and `model`. Change both together.
4. **One vocabulary.** Passes, severities, buckets and verdicts are defined in
   `references/report.md` and `schema/findings.schema.json`. Change both
   together. A test checks the example in `report.md` against the schema.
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
python3 -m unittest discover -s tests
```
