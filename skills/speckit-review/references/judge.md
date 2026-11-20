# Typed judgments

The review uses omp's `judge` role for small decisions with a fixed set of
answers. The role is meant for a fast decision model, often a local one. Such a
model returns a probability for each allowed answer. It does not read the
repository and it does not reason over long text.

Three rules follow:

1. **The judge decides, it never discovers.** It routes, merges and gates. It
   never raises a finding and it never deletes one.
2. **Small states.** A state holds only what the question needs: one claim, or
   two findings, or one finding with the lines it cites. Stay under about
   1,500 tokens per state. Long states make a decision model slow and worse.
3. **Uncertain answers go up.** When the probability is between the two
   thresholds of a question, do not decide. Send the item to the arbiter.

Call the judge through the eval tool: `judge(state, questions)` for one state,
`judgeBatch(states, questions, {...})` for several. Batch every state of one
step into one call. If a call fails or the role is not configured, skip the
question, treat every item as uncertain, and record `judge` under `degraded`.

The thresholds below are starting values. They are not calibrated. Change them
only from measured results (see `evals/README.md`, "Calibrating the judge").

## J1. Is this change cross-cutting?

Used in step 3, once per `delta` claim.

State:

```json
{"subject": "<claim.subject>", "statement": "<claim.quote>", "artifact": "<claim.artifact>"}
```

Question:

```json
{
  "cross_cutting": {
    "type": "bool",
    "instructions": "A software specification makes this statement about a planned change. Does the change alter something that code outside this one feature also depends on?",
    "criteria": {
      "true": "The change alters a shared surface: an application-wide header or security policy, middleware, authentication, a shared schema or component, an error or pagination format, global configuration, a shared database table, logging or telemetry conventions, the test harness, CI, or a dependency version.",
      "false": "The change adds or alters something that only this feature reads or writes: a new field on its own entity, a new endpoint, a new component used only by this feature."
    }
  }
}
```

Decision: mark the claim `cross-cutting` when `bool >= 0.35`. The threshold is
low on purpose. A local change checked as cross-cutting costs a few searches. A
cross-cutting change checked as local can cost a broken feature.

## J2. Do two candidates describe the same problem?

Used in step 5.1, once per pair of one candidate from each probe that share an
artifact file.

State:

```json
{
  "first": {"title": "...", "statement": "...", "artifact_line": 301, "evidence_paths": ["..."]},
  "second": {"title": "...", "statement": "...", "artifact_line": 305, "evidence_paths": ["..."]}
}
```

Question:

```json
{
  "same_problem": {
    "type": "bool",
    "instructions": "Two reviewers each reported a problem in the same specification. Would one edit to the specification resolve both reports?",
    "criteria": {
      "true": "Both reports are about the same statement or the same collision, even if they cite different lines or use different words.",
      "false": "The reports are about different statements or different collisions, even if they touch the same topic or the same file."
    }
  }
}
```

Decision: merge when `bool >= 0.80`. Keep separate when `bool <= 0.30`.
Between the two, keep separate and set `possible_duplicate_of` for the arbiter.

## J3. Does the cited evidence support the candidate?

Used in step 5.4, once per surviving candidate. Before the call, read the cited
lines yourself: for each evidence entry, take the cited line with 15 lines of
context on each side, and the artifact line with 3 lines on each side.

State:

```json
{
  "artifact_excerpt": "<the artifact lines>",
  "finding": "<candidate.statement>",
  "evidence": [{"path": "...", "excerpt": "<the cited lines>"}]
}
```

Question:

```json
{
  "support": {
    "type": "choice",
    "instructions": "A reviewer says the specification excerpt collides with the evidence excerpts in the way the finding describes. Judge only from the excerpts.",
    "criteria": {
      "supports": "The excerpts show what the finding says they show, and the collision follows from them.",
      "partial": "The excerpts are about the right thing, but they do not show the whole collision, or the finding claims more than they show.",
      "unrelated": "The excerpts do not show what the finding says, or they are about something else."
    }
  }
}
```

Decision: mark the candidate `supported` when the choice is `supports` with
`confidence >= 0.70`. Otherwise mark it `contested`. Record the choice and the
probabilities on the candidate. A `contested` candidate is not a weaker
finding. It is a finding the arbiter must re-check in the repository.

## What the judge is not used for

- Severity. It depends on the project and on what else the feature changes.
- The `intent` pass.
- Anything that needs more of the repository than the cited lines.
