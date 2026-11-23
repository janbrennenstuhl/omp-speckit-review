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

## Not confirmed

- Which model each role alias resolved to (`model: "@review_alt, @default"`).
  If `review_alt` or `review_verify` is unset, the agent silently uses the
  fallback.
- That `spec-claims` and `spec-probe-a` (`model: "@review_primary, @default"`)
  get the model and effort set on `review_primary`. The omp 19.1.0 source
  shows that only a lone `@default` inherits the lead's model, and a probe
  confirmed that `spec-probe-b`'s list reaches its first role with its
  effort. The new selector was read, not run.
- The `--max-cost` flag.
- `omp plugin link` of this repository. The first eval runs used symlinks made
  by a script that has since been removed. The omp source shows that a linked package with an `omp`
  field in `package.json` contributes `skills/` and `agents/`, and keeps the
  agents' `model` selectors. It was read, not run.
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
