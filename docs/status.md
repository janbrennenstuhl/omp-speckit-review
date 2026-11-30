# Status and known gaps

[← Back to README](../README.md)

omp-speckit-review is **version 0.1.0, experimental**. It runs end to end on
omp, headless, with both verifiers, the judge and the arbiter.

## What is measured

Little. The review has had a few full runs on one real feature, a spec that a
person had already reviewed. Those runs found some of that person's problems
and missed others, and they reported further findings that were checked
against the code and are correct. The passes were written after that feature,
so it is no fair test, and this page gives no hit rate.

Time and cost of two runs are in [Usage](usage.md#cost-and-time). There is no
benchmark result for this skill. If the review misses a problem or reports a
wrong one, please
[open an issue](https://github.com/janbrennenstuhl/omp-speckit-review/issues).

## Confirmed

- The headless flags `-p --mode json --no-session`.
- The agents, linked into `~/.omp/agent/agents/`, are found and dispatched.
- A run writes a valid `findings.json` whose cited paths, lines and quotes all
  exist.
- **`--max-cost`** (omp 19.1.0, probe of 22 November 2026). A capped headless
  run exits with status 3 and prints a `cost-gate` notice. The cap covers
  subagents. The cap is checked before each request, so a request that is
  already running can take spend past the cap.
- **Which model served each agent is recorded.** The result of omp's `task`
  tool names, for each agent, the model and thinking level it ran on. When
  `review_alt` is unset or `null`, `spec-probe-b` falls through to
  `@default`. The result shows this, but omp gives no warning. Probe of
  22 November 2026, one run with trivial tasks, not a full review.
- **An agent with a list of roles gets the role's effort; a lone `@default`
  does not.** In a probe of 23 November 2026 (omp 19.1.0, trivial tasks, not
  a full review), `spec-claims` with the earlier selector
  `"@default, @slow"` resolved through `default` at the role's thinking
  level. With a lone `@default` it had run on the lead's model at another
  level.
- **`spec-claims` and `spec-probe-a` get the model and effort set on
  `review_primary`.** Their selector is `"@review_primary, @default"`. In a
  full review of 26 November 2026 (omp 19.1.0) every agent ran on the model
  and effort of its role.
- **A linked checkout serves the skill and the agents.** The same review ran
  from a checkout linked into an omp profile, and read the skill's
  references through `skill://speckit-review`.
- **Cost.** omp's own count for that review, 4.42 USD, matched the
  provider's activity page.

## Not confirmed

- The Spec Kit extension. The tests check `extension/extension.yml` against
  the rules of Spec Kit's manifest validator, but `specify extension add
  --dev` has not been run. Not checked: that the command lands in
  `.omp/commands/`, that the hook prompt appears after `/speckit.tasks`, and
  that the command can read `skill://speckit-review`.
- The model recommendations in [Models](models.md). No pairing has been
  measured. The recommended config has not run as a whole: one review had
  every role on one model, and one with a stronger second verifier stopped at
  its cost limit.
- That the second verifier finds problems the first one misses.
- **Next steps.** The rules in `references/report.md` have not run in a full
  review. Not checked: that the arbiter writes the steps in the stated order,
  and that the apply prompt edits the right lines in a new session.

## Known gaps

- **The judge is useful for one thing so far.** With pacing, a run sent 46
  judge calls and none failed (about 39 seconds). Set beside the arbiter's
  decisions: the duplicate question ranked the two true duplicates highest of
  19 pairs; the cross-cutting question separated nothing; the evidence
  question disagreed with the arbiter on 15 of 19 candidates. The default now
  asks the duplicate question only. One run, one judge model.
- **A cross-cutting consumer was missed.** In an early run both
  verifiers listed some consumers of an application-wide policy change but not
  the one that breaks. The blast-radius pass now says how to list consumers of
  a restriction. Not measured.
- **Procedure passes.** Verifiers fill worksheets (consumers, inputs, checks,
  open decisions). In an early run both filled all four. One expected
  item was in a worksheet as a conflict but came out as a question; such
  entries must now become candidates. Not measured.
- **Too many claims.** The first full run extracted 985 claims. One verifier
  left 487 of them unchecked; the other marked 697 as correct. The playbook
  now records a repeated statement once, sets a priority on each claim, and
  has a ceiling of 300. Verifiers work in priority order and may mark a claim
  as correct only with the line that proves it. None of this is measured yet.
- **Findings were capped.** The first full run returned exactly 12 findings,
  the limit at the time. The limit is gone, and every candidate must now end
  in a finding, a question or the `dropped` list.
- **Checks added from an architecture review are not measured.** The passes
  now also look for a fact stored a second time, statements the feature
  makes false, a check that reads another value than the one used, inputs
  that almost match, absolutes, examples that restrict nothing, missing
  journey tests and missing telemetry tasks. Rules and decision records the
  branch changes count as proposals. Their effect is not measured. They
  add work to both verifiers, so the claim budget may need a new look.
- **Cost is known for one config only.** See [Usage](usage.md#cost-and-time).
