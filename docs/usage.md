# Usage

[← Back to README](../README.md)

## Run a review

In a repository that uses Spec Kit, on the feature branch:

```
/skill:speckit-review
```

With the [Spec Kit extension](installation.md#3-the-spec-kit-extension-optional),
use `/speckit.spec-review.run` instead. It takes the same arguments.

More examples:

```
/skill:speckit-review specs/123-my-feature probes=1
/skill:speckit-review focus="the session cache" passes=ground-truth,blast-radius
/skill:speckit-review judge=off out=./review-123
```

## When to run it

After `/speckit.tasks`, when spec, plan and tasks exist, and before you open
the spec pull request. The extension's hook offers it at that point.

The review does not repeat `speckit-analyze`. Run the two in either order.

It works with fewer artifacts too:

| You have | Passes that run |
|---|---|
| `spec.md` only | intent, ground truth, semantics, governance |
| `spec.md` and `plan.md` | all of the above and blast radius |
| `spec.md`, `plan.md`, `tasks.md` | all six, including feasibility |

## Arguments

| Argument | Default | Meaning |
|---|---|---|
| feature directory | resolved the way Spec Kit resolves it | The feature to review |
| `base=<commit>` | merge base with the default branch | The commit that holds the existing behavior |
| `probes=1` or `2` | `2` | One verifier is cheaper and skips the cross-examination |
| `judge=lean`, `full` or `off` | `lean` | `lean` asks the judge about duplicates only. `full` adds two experimental questions. `off` asks none |
| `judge-concurrency=<n>` | `2` | Judge requests sent at the same time. Use `1` for a slow local model |
| `passes=<list>` | all that apply | Limit the review to some of `intent,ground-truth,blast-radius,semantics,feasibility,governance` |
| `focus="<text>"` | none | Where to look first. It never removes a pass |
| `out=<dir>` | a new directory under the temp directory | Where the run's files go |

## Read the report

The report is printed in your session. It has:

- a **verdict** for the feature;
- **findings**, each ready to paste as a review comment;
- **questions**, for problems the review could not prove from the code;
- **what held**: the statements it checked and found correct;
- **what was not checked**, and why.
- **next steps**: the prompts to run, in order, to act on the review.

A finding looks like this:

```markdown
### F1 · blocker · New rate-limit header breaks the export job
`specs/123-orders/spec.md:301`
> Every response MUST carry `Retry-After` when the limit is reached.

The export job treats any `Retry-After` as a fatal upstream error and aborts
the batch. Evidence: `jobs/export.py:88` (raises on the header).

**Change:** Exempt the internal export client, or change the job to back off.
proposed · found by a, b · agreed
```

The last line says how sure the review is: who found it (`a`, `b` or both),
and whether the other verifier agreed, narrowed it, or failed to disprove it.

## Act on the review

The report ends with **Next steps**: one prompt per step for the whole
feature, not one per finding. Run them in a new session, because the review
fills the one it ran in. Each prompt names the run directory and the finding
ids, so the new session needs no memory of the review.

| Step | What you do |
|---|---|
| Decide | Choose between `change` and `alternative` for each `proposed` finding. Findings on contracts, decision records or project rules stay with you |
| Apply | Paste the prompt. It edits the cited lines in the feature directory and skips any line that moved since the review |
| Clarify | Run `/speckit.clarify` with the review's questions, at most five at a time |
| Regenerate | Run `/speckit.tasks` once, when spec or plan changed |
| Recheck | Run `/speckit.analyze`, and accept the review that `/speckit.tasks` offers |

The steps never use `/speckit.specify` or `/speckit.plan`. The first creates
a new feature, and the second rewrites whole files.

The default run directory is under the temp directory. If you act on the
review later, pass `out=<dir>` so the findings are still there.

## The run directory

The last line of the output names the run directory. It holds:

| File | Content |
|---|---|
| `report.md` | The review as printed |
| `findings.json` | The same, machine-readable ([schema](../schema/findings.schema.json)) |
| `claims.json` | Every extracted claim with its line |
| `probe-a.json`, `probe-b.json` | Each verifier's candidates, before merging |
| `candidates.json`, `judge.json` | The merged candidates, and every judge call |
| `run.json` | Feature, commits, arguments, and every degraded part with its reason |

Nothing is written into your repository.

## When parts are missing

The review degrades instead of failing. The report header names each degraded
part, because it changes how far you can rely on the result.

| Missing | What happens |
|---|---|
| `review_alt`, or `probes=1` | One verifier, no cross-examination |
| `judge`, or `judge=off` | The arbiter decides every duplicate pair |
| Subagents | Your session runs the passes itself, one at a time |
| `plan.md` and `tasks.md` | Only the passes that need `spec.md` run |
| A git repository | The review stops. It needs the code |

## Cost and time

Two verifiers read a large part of the repository, so a review is slow and
not cheap. Two full runs on one real feature, with omp 19.1.0 and two
verifiers:

| Date | Models | Time | Cost |
|---|---|---|---|
| 26 November 2026 | Every role on GPT 6.2 Sol `:medium` | 23.5 minutes | 4.42 USD |
| 25 November 2026 | The second verifier on Claude Sonnet 5.5 `:high`, the rest as above | Stopped after 31.8 minutes | Stopped by a 5 USD limit before the report |

In the second run the Sonnet verifier alone cost 3.58 USD and took 26.5
minutes. The same pass on Sol cost 0.92 USD and took 5.3 minutes. The
recommended config in [Models](models.md) has not been timed as a whole.

Start with `probes=1` on a small feature. Set a limit with omp's `--max-cost`
flag. A run that reaches it stops with exit status 3 and writes no report.
