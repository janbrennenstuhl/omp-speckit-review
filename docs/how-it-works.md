# How it works

[← Back to README](../README.md)

The review answers one question: *if the team implements this feature exactly
as written, what goes wrong?*

## Claims first, then checks

The unit of work is a **claim**: one statement in the artifacts that can be
true or false. "The orders endpoint returns `total_cents`" is a claim. So is
"T12 adds a test that fails when the cache is stale".

The review extracts the claims once. Then it checks each one against the
repository. Every claim ends as a finding, a question, held, or not checked,
so you can see what the review covered.

```mermaid
flowchart LR
    A["spec.md<br/>plan.md<br/>tasks.md"] --> C["spec-claims<br/>extracts claims"]
    C --> PA["spec-probe-a<br/>checks against the code"]
    C --> PB["spec-probe-b<br/>checks against the code"]
    PA --> X["cross-examination<br/>each tries to disprove the other"]
    PB --> X
    X --> J["merge duplicates<br/>with the judge"]
    J --> R["spec-arbiter<br/>re-checks, rates, writes"]
    R --> O["report.md<br/>findings.json"]
```

| Step | Who | Role | What happens |
|---|---|---|---|
| 1 | lead (your session) | your model | Resolves the feature directory, head and base |
| 2 | `spec-claims` | `review_primary`, else `default` | Extracts every claim from the artifacts, without reading code |
| 3 | lead | — | Keeps the extractor's tags for cross-cutting changes |
| 4 | `spec-probe-a`, `spec-probe-b` | `review_primary`, `review_alt` | Two verifiers check the claims against the repository, blind to each other |
| 5 | lead and both verifiers | `judge`, `review_primary`, `review_alt` | Merges duplicates. Each verifier tries to disprove the other's findings |
| 6 | `spec-arbiter` | `review_verify`, else `slow` | Runs the intent pass, re-checks contested findings, sets severity, writes the report |

## Six passes

The verifiers run five passes. The arbiter runs the first.

| Pass | Question |
|---|---|
| Intent and fit | Is this the right change, and does it fit the project? |
| Ground truth | Is what the artifacts say about today true? |
| Blast radius | What else changes when this is implemented as written? |
| Semantics | Do the rules agree with each other for real inputs? |
| Feasibility | Can the tasks be carried out, and do the checks prove anything? |
| Governance and hygiene | What is still open, and is the document fit to be the record? |

## Three rules

- **Evidence or question.** A finding needs the artifact line and a
  `path:line` that collides with it. Without the second, it is a question.
- **Read-only.** The review writes only to its run directory. It never
  changes a tracked file, commits or comments. The agents have a shell and a
  write tool, because they read the Git history and write their results to
  the run directory. The instructions set the limit, not a sandbox. Run the
  review in a container or a virtual machine if you review a repository that
  you do not trust at all.
- **Report what held.** The report lists the statements that were checked and
  are correct.

## Why two verifiers

A single model makes confident mistakes and misses the same things every
time. A second verifier from another model family misses different things.
Instead of voting, each verifier tries to disprove the other's findings from
the repository, and a rebuttal needs a cited line too.

The judge only answers narrow questions with a probability. It never raises
or deletes a finding. Uncertain answers go to the arbiter.

For the reasons behind each decision, see [Design](design.md).
