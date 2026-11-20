# omp-speckit-review: agent context

This repository holds a review skill for oh-my-pi (omp), four omp agent
definitions, and an eval harness. Read `README.md` for what it does and
`docs/design.md` for why.

## Layout

| Path | Content | Rule |
|---|---|---|
| `skill/speckit-review/SKILL.md` | The lead's playbook | Keep it short; detail belongs in `references/` |
| `skill/speckit-review/references/` | `claims.md`, `passes.md`, `judge.md`, `report.md` | The single source of the instructions |
| `agents/` | Thin omp agent definitions | Name, role and a few lines; no instructions that belong in a reference |
| `config/roles.example.yml` | Example model roles | Placeholders only, never a real model ID |
| `evals/eval.py` | The harness | Python 3.9+, standard library only |
| `evals/cases/` | Pinned cases with expected findings | Every item verified against the repository at `head` |

## Rules

1. **Never tune the skill to an eval case.** Do not put a case's file names,
   identifiers or wording into the skill or the agents. Examples in the skill
   must be generic. A test enforces part of this.
2. **Roles, not models.** No model ID in the skill, the agents or committed
   config.
3. **The two probe agents are identical** apart from `name`, `description`
   and `model`. Change both together.
4. **One vocabulary.** Passes, severities, buckets and verdicts are defined in
   `references/report.md`, `evals/schema/findings.schema.json` and
   `evals/eval.py`. Change all three together.
5. **State what was not verified.** This project was written without an omp
   runtime. When you confirm or disprove an item under "Known gaps" in the
   README, update that list.
6. Write documentation in plain, short sentences.

## Checks

Run before every commit:

```sh
python3 -m unittest discover -s evals/tests
python3 evals/eval.py validate
bash -n install.sh
```
