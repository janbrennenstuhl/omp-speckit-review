# Typed judgments

The review uses omp's `judge` role for small decisions with a fixed set of
answers. The role is meant for a fast decision model, often a local one. Such a
model returns a probability for each allowed answer. It does not read the
repository and it does not reason over long text.

Three rules follow:

1. **The judge decides, it never discovers.** It routes, merges and gates. It
   never raises a finding and it never deletes one.
2. **Few, small, slow.** Ask only what a cheaper rule cannot settle, keep each
   state short, and send few requests at a time. See "Load control".
3. **Uncertain answers go up.** When the probability is between the two
   thresholds of a question, do not decide. Send the item to the arbiter.

The thresholds below are starting values. They are not calibrated. Change them
only from measured results (see `evals/README.md`, "Calibrating the judge").

## Load control

A local decision model serves a few requests at a time. `judgeBatch` sends up
to 32 at once unless told otherwise, and retries each failure. Requests then
queue behind each other and time out, and the retries add more load. Follow
every rule in this section. They matter more than any single judgment.

### Mode

The `judge` argument selects how much the judge is used:

| Mode | Questions asked |
|---|---|
| `lean` (default) | J2 only. Every candidate goes to the arbiter as `contested` |
| `full` | J1, J2 and J3. J1 and J3 are experimental |
| `off` | None. Same as a missing `judge` role |

J2 is the default because it is the one question where a decision model's
answers have agreed with the rest of the review: the two candidates are short,
and "same problem or not" needs nothing else. J1 and J3 ask the judge about
things it cannot see. Whether a change is cross-cutting depends on the
repository, and whether evidence supports a finding depends on more code than
fits in a short state. In the one run measured so far, J1 put every claim it
was asked about above its threshold, and J3 called most candidates unrelated
that the arbiter then confirmed in the repository. Use `full` to measure
them, not to rely on them.

### Pacing

1. **Set the concurrency on every call.** Use the `judge-concurrency` argument,
   default `2`: `judgeBatch(states, questions, { concurrency: 2, retries: 1 })`.
   Never call `judgeBatch` without `concurrency`.
2. **Warm up.** Before the first batch of a run, send one `judge()` call with
   the first state and wait for it. A local model can need a minute to load,
   so the first request is often slow or fails. Make up to three attempts:
   wait 15 seconds after the first failure and 30 seconds after the second.
   If all three fail, do not send the batch: run in mode `off`, record `judge`
   under `degraded`, and write the reason with the error text to `off_reason`
   in `judge.json`. Log every warm-up attempt as an entry with the question
   `warmup`.
3. **Send chunks of at most 16 states.** Wait for one chunk to finish before
   you send the next.
4. **Back off.** If more than a quarter of a chunk fails, send the rest of the
   step with `concurrency: 1` and `retries: 0`. If more than a quarter fails
   again, stop asking for this step. Treat every unanswered item as uncertain
   and record `judge-partial` under `degraded`.
5. **Never loop.** One item gets at most two attempts in a run. Do not
   re-send failed items "to be sure".
6. **Stay inside the budget.** A run asks at most 100 states in total. Spend
   them in this order: J3, then J1, then J2. Items beyond the budget are
   uncertain.

### Fewer states

Settle what a rule can settle before you ask. Each question below says which
items need no judge.

### Smaller states

Cut every text field before the call. Do not send a whole file, a whole
section or a whole finding.

| Question | Limit per state |
|---|---|
| J1 | `subject` and `statement` only. `statement` cut to 300 characters |
| J2 | Each `title` cut to 120 characters, each `statement` to 400 |
| J3 | Artifact line with 2 lines on each side. At most 2 evidence entries, each the cited line with 6 lines on each side, cut to 1,500 characters |

### Record

Write `<run>/judge.json`. The eval harness reads it to report judge load:

```json
{
  "schema": "speckit-review/judge@1",
  "mode": "full",
  "concurrency": 2,
  "timing": "per_call",
  "entries": [
    {"question": "J1", "ids": ["C012"], "ok": true, "answer": {"bool": 0.81}, "ms": 140},
    {"question": "J3", "ids": ["A4"], "ok": false, "error": "timeout", "ms": 3000}
  ],
  "skipped": {"J1": 31, "J2": 54, "J3": 6},
  "stopped": ["J2"],
  "off_reason": null
}
```

Always write this file, also when the judge was never asked. Then `entries`
is empty or holds only the warm-up attempts, and `off_reason` says why: the
argument `judge=off`, no eval tool, no `judge` role, or the warm-up error
text. A reader must be able to tell "not configured" from "configured and
failing".

One entry per state sent, including failures and warm-up attempts. `ms` is
the duration of that one call. If you can only measure from the start of the
batch, write those values and set `timing` to `since_batch_start`; if you
cannot measure at all, write `null` and set `timing` to `none`. `skipped` counts the items a rule
settled without the judge. `stopped` lists the questions that hit the back-off
limit or the budget.

## J1. Is this change cross-cutting?

Used in step 3, in mode `full` only.

**Without the judge:** a `delta` the extractor already tagged `cross-cutting`
stays `cross-cutting`. The judge can only add the tag, so asking again gains
nothing. Ask only for deltas tagged `local`, and ask once per distinct
`subject`: claims that share a subject share the answer.

State:

```json
{"subject": "<claim.subject>", "statement": "<claim.quote>"}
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

A failed or skipped J1 item keeps the extractor's tag.

## J2. Do two candidates describe the same problem?

Used in step 5.1, for pairs of one candidate from each probe.

**Without the judge:** decide most pairs by rule. Take a pair of candidates
`a` and `b`:

| Condition | Result |
|---|---|
| Different artifact file | Not the same. Do not ask |
| Same file, and they share a `claim_ids` entry and an evidence path | The same. Merge. Do not ask |
| Same file, and their artifact lines are within 15 lines, or they share an evidence path, or they share a `claim_ids` entry | Ask the judge |
| Anything else | Not the same. Do not ask |

Each candidate takes part in at most three questions. When more partners
qualify, keep the three with the nearest artifact lines.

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
Between the two, and for a failed or skipped item, keep separate and set
`possible_duplicate_of` for the arbiter.

## J3. Does the cited evidence support the candidate?

Used in step 5.4, in mode `full` only.

**Without the judge:** these candidates need no gate, because their status is
already decided:

- `agreed`: both probes found it independently. It goes to the arbiter as
  `agreed`.
- `refuted` in the cross-examination: it goes to the arbiter as `refuted`.

Ask only for candidates that one probe raised and the other upheld or
narrowed, and, with `probes=1`, for every candidate.

Before the call, read the cited lines yourself and cut them to the limits
under "Smaller states".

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

Decision: mark the candidate `supported` when `probabilities.supports >= 0.70`.
Otherwise, and for a failed or skipped item, mark it `contested`. Decide on
the probability, not on `confidence`: omp's `confidence` is the distance of
the top answer above chance, so with three answers a confidence of 0.70 means
a probability of 0.80. Record the choice and the probabilities on the candidate. A
`contested` candidate is not a weaker finding. It is a finding the arbiter
must re-check in the repository.

## What the judge is not used for

- Severity. It depends on the project and on what else the feature changes.
- The `intent` pass.
- Anything that needs more of the repository than the cited lines.
