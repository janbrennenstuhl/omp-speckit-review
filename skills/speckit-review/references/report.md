# Arbitration and report

The arbiter turns candidates into the review. It reads `run.json`,
`claims.json`, `candidates.json` and the artifacts, and it has the repository.

## candidates.json

The lead writes this file in step 5. It holds every candidate from both probes
after merging, in the probe candidate format from `passes.md`, plus:

```json
{
  "schema": "speckit-review/candidates@1",
  "candidates": [
    {
      "id": "A1",
      "found_by": ["a", "b"],
      "merged_ids": ["A1", "B3"],
      "status": "agreed",
      "rebuttal": {"result": "upheld", "statement": "...", "evidence": []},
      "judge": {"support": "supports", "confidence": 0.91},
      "possible_duplicate_of": null
    }
  ],
  "questions": [],
  "held": [],
  "not_checked": []
}
```

`status` is one of `agreed`, `supported`, `contested`, `refuted`. `rebuttal`
and `judge` are `null` when that step did not run. `questions`, `held` and
`not_checked` are the union of both probes' lists, with one entry per claim:
a claim both probes found `held` is listed once, and a claim one probe found
`held` and the other raised as a candidate stays a candidate only.

## Arbitration

1. Run the `intent` pass from `passes.md`, section 1, unless it is not selected.
2. For every candidate marked `contested`, `refuted` or `possible_duplicate_of`:
   open the artifact line and every evidence line, and decide from the
   repository.
   - **Keep** it when the collision is real.
   - **Narrow** it when part is real. Rewrite the statement to the true part.
   - **Drop** it when it is wrong. Record it under `dropped` with the reason
     and the `path:line` that shows it. Never drop without a reason.
     "Wrong" means the collision is disproved: the cited lines do not say what
     the candidate says, or other code handles the case. A candidate that says
     the artifacts build more than is needed is not disproved by showing that
     the existing behavior is fine. If you disagree with such a candidate on
     judgment, not on fact, keep it as a `proposed` finding with your
     objection as the `alternative`, or turn it into a question. Do not drop
     it.
   - **Merge** duplicates. Keep the more specific statement and all evidence.
3. Candidates marked `agreed` or `supported` are kept unless you see a reason
   in the repository to drop them. Spot-check at least three of them.
4. Read the probes' worksheets: the `worksheets` object in `probe-a.json` and
   `probe-b.json` in the run directory (`passes.md`, "Worksheets"). They can hold a
   problem that no candidate was written for: a consumer marked `breaks`, an
   input marked `conflict`, a check that is not available or has nothing it
   could fail on, a decision marked `closable_now`. Check each such entry in
   the repository and make a finding of your own when it holds. If a probe
   left a worksheet empty, name that pass in the report header as not run.
5. Turn a candidate into a question only when you cannot tell from the
   repository whether the colliding case can occur at all. A collision that
   depends on configuration, deployment or data is still a finding when the
   repository allows or documents the case: a setting that accepts the value,
   an example in a contract, a test that uses it. State the condition in the
   finding ("when the upload bucket is in another region, ...") and keep
   the severity the collision has when the condition holds.
6. Set severity and bucket for each finding.
7. Decide the verdict.

### Severity

| Severity | Use when implementing as written would |
|---|---|
| `blocker` | break a feature that works today, break a published contract, weaken a security control, or lose data |
| `major` | build on a false statement about the existing system, require work no task names, verify nothing, add scope that existing code makes unnecessary, or follow two rules that contradict each other |
| `minor` | leave the record unclear: a decision stated twice, process residue, a decision that could be closed now |

When two levels fit, choose by what is wasted if nobody notices: a production
defect is a `blocker`, wasted implementation work is `major`, wasted reading
time is `minor`.

### Bucket

| Bucket | Meaning |
|---|---|
| `auto` | One correct edit to the artifacts exists and needs no decision. A wrong field name in an example is `auto`. An edit to a contract file, a decision record or a project rule is never `auto` |
| `proposed` | A concrete change exists, but it alters scope, a contract, a security decision or a design choice that has a real alternative. Give the alternative |
| `question` | No concrete change is possible without an answer from the author |

When in doubt between `auto` and `proposed`, choose `proposed`.

### Verdict

- `revise`: at least one `blocker`, or three or more `major` findings.
- `discuss`: `major` findings or open questions, no `blocker`.
- `ready`: only `minor` findings or none.

Never give `ready` when a selected pass did not run or when `run.json` lists a
degraded mode that removed a verifier. Give `discuss` and say why.

## findings.json

Write `<run>/findings.json`. Scripts read this file, so follow the format
exactly. `schema/findings.schema.json` in the omp-speckit-review repository is
the formal definition.

```json
{
  "schema": "speckit-review/findings@1",
  "feature_dir": "specs/123-example",
  "head": "<full sha>",
  "base": "<full sha>",
  "artifacts": ["spec.md", "plan.md", "tasks.md"],
  "passes": ["intent", "ground-truth", "blast-radius", "semantics", "feasibility", "governance"],
  "degraded": [],
  "verdict": "revise",
  "summary": "Two sentences. What the feature is, and the most important thing wrong with it as written.",
  "findings": [
    {
      "id": "F1",
      "pass": "blast-radius",
      "severity": "blocker",
      "bucket": "proposed",
      "title": "Short statement of the problem",
      "artifact": {"path": "specs/123-example/spec.md", "line": 301, "quote": "exact words"},
      "claim_ids": ["C041"],
      "evidence": [
        {"path": "internal/http/server.go", "line": 88, "note": "what this line shows"}
      ],
      "statement": "One to three sentences: what collides with what, and what happens.",
      "change": "The smallest change to the artifacts that resolves it.",
      "alternative": "The main other option, or null.",
      "provenance": {
        "found_by": ["a", "b"],
        "candidate_ids": ["A3", "B7"],
        "rebuttal": "agreed",
        "judge": {"support": "supports", "confidence": 0.91}
      }
    }
  ],
  "questions": [
    {
      "id": "Q1",
      "artifact": {"path": "specs/123-example/spec.md", "line": 120, "quote": "exact words"},
      "question": "One sentence.",
      "why": "What was checked and why it did not settle the matter.",
      "candidate_ids": ["B5"]
    }
  ],
  "held": [
    {"claim_id": "C007", "evidence": {"path": "api/openapi.yaml", "line": 412}}
  ],
  "not_checked": [
    {"claim_id": "C090", "reason": "Needs a running database"}
  ],
  "dropped": [
    {"candidate_id": "B4", "reason": "Handled by the fallback at web/src/Icon.tsx:22"}
  ],
  "next_steps": [
    {"step": 1, "kind": "decide", "finding_ids": ["F1"], "prompt": null,
     "note": "F1: keep `change` or take `alternative`. Edit F1=change in step 2 to F1=alternative if you take it."},
    {"step": 2, "kind": "apply", "finding_ids": ["F1"],
     "prompt": "Apply findings F1=change from /tmp/speckit-review/20261126-1402/findings.json. For each finding, open artifact.path at artifact.line and check that artifact.quote is there. Replace it with the chosen text. Skip a finding whose quote is not at its line, and say so. If HEAD is not the head in findings.json, say so first. Edit only files in specs/123-example. Commit nothing.",
     "note": null},
    {"step": 3, "kind": "clarify", "finding_ids": ["Q1"],
     "prompt": "/speckit.clarify Q1: One sentence.", "note": null},
    {"step": 4, "kind": "regenerate", "finding_ids": [],
     "prompt": "/speckit.tasks", "note": "spec.md changed in steps 2 and 3."},
    {"step": 5, "kind": "recheck", "finding_ids": [],
     "prompt": "/speckit.analyze", "note": "Then accept the review that /speckit.tasks offers. The run directory is under the temp directory: it must still exist when you run step 2."}
  ],
  "stats": {"claims": 143, "candidates": 19, "findings": 8, "questions": 3, "held": 96, "not_checked": 5, "dropped": 4}
}
```

Rules:

- Number findings `F1`, `F2`, ... in report order: by severity, then by pass in
  the order of `passes.md`, then by artifact line.
- `provenance.found_by`: `a`, `b` or `arbiter`. `provenance.candidate_ids`:
  the ids of every candidate this finding was made from, as they appear in
  `candidates.json` and the probe files; empty for a finding of your own.
  `provenance.rebuttal`: one of `agreed`, `upheld`, `narrowed`, `refuted`,
  `none`. `provenance.judge` is `null` when the judge did not run.
- **Every candidate has exactly one fate.** Each id in `candidates.json` must
  appear in one finding's `candidate_ids`, in one question's `candidate_ids`,
  or under `dropped`. Check this before you write the file. A candidate that
  vanishes cannot be reviewed by anyone.
- Every path is relative to the repository root. Every line number is read
  from the file.
- A finding always has at least one `evidence` entry. If you cannot give one,
  it is a question.
- `held` and `not_checked` hold each claim once. `stats.held` counts claims,
  not entries from two verifiers. Keep a `held` entry only when it carries
  evidence with `path` and `line`; move the others to `not_checked` with the
  reason `no evidence given`.
- There is no limit on findings. Keep every finding that survives your
  check. Merge findings with the same cause into one; that is the only reason
  to reduce the number. The report shows the less severe ones in short form.

## Next steps

After the findings, write `next_steps`: the steps the author runs to act on
the review, in order. A step is one prompt for the whole feature, never one
per finding. The author runs the steps in a new session, because this one is
full. Each prompt must therefore stand alone: it names the run directory in
full and the finding ids, and it assumes no memory of this review.

Build the steps from the buckets, in the order of the table. Leave a kind out
when nothing goes into it, and number the steps that remain from 1.
With no findings and no questions, `next_steps` is empty.

| Order | `kind` | What goes in | `prompt` |
|---|---|---|---|
| 1 | `decide` | Every `proposed` finding, every finding on a contract file, decision record or project rule, and every question that `clarify` cannot take | `null`. The `note` names each id and what the author chooses |
| 2 | `apply` | Every `auto` finding and every `proposed` finding on an editable artifact, the latter as `F2=change` | The apply prompt below |
| 3 | `clarify` | Questions and `question` findings whose artifact is `spec.md`, at most five per step. Write a second `clarify` step for more | `/speckit.clarify` followed by `Q1: <question> Q2: <question>` |
| 4 | `regenerate` | Nothing; it follows from steps 2 and 3 | `/speckit.tasks`, when step 2 or 3 changes `spec.md`, `plan.md`, `research.md` or `data-model.md` |
| 5 | `recheck` | Findings on `tasks.md` that a regeneration would overwrite | `/speckit.analyze`. The `note` says to accept the review that `/speckit.tasks` offers, or to run it again |

Rules:

- An editable artifact is `spec.md`, `plan.md`, `tasks.md`, `research.md`,
  `data-model.md` or `quickstart.md` in the feature directory. A finding on
  anything else goes to `decide`, never to `apply`.
- When a `regenerate` step exists, a finding on `tasks.md` does not go to
  `apply`, because `/speckit.tasks` replaces the file. List it under
  `recheck` instead, so the author checks the new `tasks.md` for it.
- The `apply` prompt is: "Apply findings `<ids>` from
  `<run>/findings.json`. For each finding, open artifact.path at
  artifact.line and check that artifact.quote is there. Replace it with the
  chosen text. Skip a finding whose quote is not at its line, and say so. If
  HEAD is not the head in findings.json, say so first. Edit only files in
  `<feature_dir>`. Commit nothing." Write `<run>` as an absolute path.
- Never write `/speckit.specify`, `/speckit.plan` or `/speckit.constitution`
  into a step. `specify` creates a new feature, and `plan` and `constitution`
  rewrite whole files. A finding that needs a rule changed goes to `decide`,
  and the `note` says so.
- When the run directory is under the temp directory, the last step's `note`
  says that the directory must still exist when the author runs step 2.

## report.md

Write `<run>/report.md` in this form. Keep it readable in three minutes.

````markdown
# Spec review: <feature title>

**Verdict: REVISE | DISCUSS | READY** · <n> findings (<b> blocker, <m> major, <i> minor) · <q> questions
Feature `<feature_dir>` at `<head, 8 characters>` · passes: <list> · verifiers: <1 or 2><, degraded: list>

<summary: two sentences>

## Findings

### F1 · blocker · <title>
`<artifact path>:<line>`
> <quote>

<statement> Evidence: `<path>:<line>` (<note>)<; more evidence>.

**Change:** <change>
**Alternative:** <alternative, omit the line when null>
<bucket> · found by <a, b> · <rebuttal>

### F2 · ...

### Minor

<Write blocker and major findings in the full form above. Write the first
five minor findings in full as well. Write any further minor finding as one
line:>

- **F14** `<artifact path>:<line>` <title>. Evidence: `<path>:<line>`. Change: <change>

## Questions

1. `<artifact path>:<line>` <question> (<why>)

## Checked and held

<n> statements were checked against the repository and are correct. The ones
that carry the design:

- `<artifact path>:<line>` <subject> → `<evidence path>:<line>`
- ... (at most ten; the full list is in findings.json)

## Not checked

- <claim subject>: <reason>

## Dropped

<n> candidates were dropped after re-checking. <One line per dropped candidate
that a reader might otherwise expect to see, with the reason.>

## Next steps

Run these in a new session, in this order.

1. **Decide** <note>
2. **Apply**
   ```text
   <prompt>
   ```
<... one numbered item per entry of next_steps, the prompt in a text block,
the note after it. Omit the section when next_steps is empty.>
````

Writing rules for the report:

- Write each finding so that it can be pasted as a review comment on its
  artifact line without editing.
- State what happens, not what might be considered. "The export job gets a
  401 after this change", not "this may have implications for other clients".
- One finding per problem. Do not repeat a finding in the summary beyond naming it.
- No praise, no general advice, no closing paragraph.
