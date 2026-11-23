# Status and known gaps

[← Back to README](../README.md)

omp-speckit-review is **v0**. It runs end to end on omp, headless, with both
verifiers, the judge and the arbiter. It has been measured on one case only.

## Results so far

On the one eval case, the second run reported five of the eight problems a
human reviewer had found. It also reported eight further findings that were
checked against the code and are correct. That is one run, on the case the
passes were written after. It proves little.

Details and every run: [omp-review-evals](https://github.com/janbrennenstuhl/omp-review-evals#results-so-far).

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

## Not confirmed

- That `spec-claims` and `spec-probe-a` (`model: "@review_primary, @default"`)
  get the model and effort set on `review_primary`. The omp 19.1.0 source
  shows that only a lone `@default` inherits the lead's model, and a probe
  confirmed that a list reaches its first set role with its effort. The new
  selector was read, not run.
- `omp plugin link` of this repository, for the skill. The first eval runs
  used symlinks made by a script that has since been removed. In a probe of
  22 November 2026, omp found and dispatched the linked agents and kept
  their `model` selectors. That the linked `skills/` directory serves
  `skill://speckit-review` was not tested: the probe read no skill file.
- The Spec Kit extension. The tests check `extension/extension.yml` against
  the rules of Spec Kit's manifest validator, but `specify extension add
  --dev` has not been run. Not checked: that the command lands in
  `.omp/commands/`, that the hook prompt appears after `/speckit.tasks`, and
  that the command can read `skill://speckit-review`.
- The model recommendations in [Models](models.md). No pairing has been
  measured.

## Known gaps

- **The judge is useful for one thing so far.** With pacing, a run sent 46
  judge calls and none failed (about 39 seconds). Set beside the arbiter's
  decisions: the duplicate question ranked the two true duplicates highest of
  19 pairs; the cross-cutting question separated nothing; the evidence
  question disagreed with the arbiter on 15 of 19 candidates. The default now
  asks the duplicate question only. One run, one judge model.
- **The grader's matches need a human look.** The matcher pairs findings with
  expected items by line, evidence file and keywords. On the second eval run
  it made two wrong matches and missed a right one. `grade` now prints each
  match with the finding's title, and a case can list terms a finding must
  mention. Confirm the matches before you quote a recall number.
- **A cross-cutting consumer was missed.** In the second eval run both
  verifiers listed some consumers of an application-wide policy change but not
  the one that breaks. The blast-radius pass now says how to list consumers of
  a restriction. Not measured.
- **Procedure passes.** Verifiers fill worksheets (consumers, inputs, checks,
  open decisions). In the second eval run both filled all four. One expected
  item was in a worksheet as a conflict but came out as a question; such
  entries must now become candidates. Not measured.
- **Too many claims.** The first eval run extracted 985 claims. One verifier
  left 487 of them unchecked; the other marked 697 as correct. The playbook
  now records a repeated statement once, sets a priority on each claim, and
  has a ceiling of 300. Verifiers work in priority order and may mark a claim
  as correct only with the line that proves it. None of this is measured yet.
- **Findings were capped.** The first eval run returned exactly 12 findings,
  the limit at the time. The limit is gone, and every candidate must now end
  in a finding, a question or the `dropped` list.
- **Checks added from an architecture review are not measured.** The passes
  now also look for a fact stored a second time, statements the feature
  makes false, a check that reads another value than the one used, inputs
  that almost match, absolutes, examples that restrict nothing, missing
  journey tests and missing telemetry tasks. Rules and decision records the
  branch changes count as proposals. No eval run has used these yet. They
  add work to both verifiers, so the claim budget may need a new look.
- **Cost is not measured.** See [Usage](usage.md#cost-and-time).
