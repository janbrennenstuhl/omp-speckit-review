# Models

[← Back to README](../README.md)

This page is the single source for model guidance. The README and
`config/roles.example.yml` only point here.
[branch-review](https://github.com/janbrennenstuhl/omp-branch-review) follows
the same scheme, so one config serves both skills.

The skill names **roles**, never models. You pick a model for each role once,
in your omp config.

## The scheme

Two standard omp roles carry the review:

- **`default` is the workhorse.** Claim extraction and the first verifier run
  on it. It must read code and long text well, and be cheap enough for the
  bulk of the work. Recommended: GPT‑6.2 Sol at `:medium`.
- **`slow` is the exception.** Only the seat where one mistake decides what
  you read uses it. It may be expensive, because it runs rarely.
  Recommended: Claude Opus 5.5 at `:high`.

In speckit-review, `slow` serves one of four agents: the **arbiter**. It runs
the intent pass, re-checks every contested finding in the code, sets the
severity and writes the report, so it decides what you read. The config sets
`review_verify` to the same model as `slow`, so the arbiter stays on it even if
you change `slow` for other omp work. Everything else runs on `default` or on
a model from another family.

The two recommended models come from two families. That is on purpose: the
arbiter judges the first verifier's findings, and a judge from another family
does not share its blind spots.

## The roles

| Role | Used by | What it does | What matters | Recommended |
|---|---|---|---|---|
| your session | the lead | Resolves the feature, dispatches the agents, merges results | Follows a long procedure reliably | the model you work with |
| `default` (standard) | `spec-claims`, `spec-probe-a` | Extracts every checkable statement from the artifacts. Then checks the claims against the repository and cites `path:line` | Careful reading at volume, often 200 to 300 claims. A claim it misses is never checked | GPT‑6.2 Sol `:medium` |
| `slow` (standard) | `spec-arbiter` | Runs the intent pass, re-checks contested findings in the code, sets severity, writes the report | The best judgment you have. Used only here | Claude Opus 5.5 `:high` |
| `review_alt` | `spec-probe-b` | Does the same check as `spec-probe-a`, blind to it. Then tries to disprove its findings | A **different model family** than `default`. Its value is that it makes different mistakes | Claude Sonnet 5.5 `:high` |
| `review_verify` | `spec-arbiter` | The model that decides what you read | Set it to your `slow` model, so the arbiter stays fixed when you change `slow` for other omp work | Claude Opus 5.5 `:high` |
| `judge` | the lead | Answers one typed question: are these two findings the same problem? | Fast, cheap and well calibrated. Optional | TypeSafe Jev 1.14 |

Why these picks:

- **`default`: GPT‑6.2 Sol `:medium`.** Two of four agents and most of the
  tokens run on this role. On public review benchmarks GPT‑6.1 Sol is level
  with Opus 5.5 (89% against 90% of bugs caught on CodePanel) with fewer false
  alarms, and Sol uses far fewer tokens per agentic task. Raise it to `:high`
  before you move an agent to `slow`.
- **`slow`: Claude Opus 5.5 `:high`.** The arbiter is one agent, so a strong
  model costs little. Published cross-model studies found Claude the better
  checker of OpenAI output than the reverse.
- **`review_verify`: Claude Opus 5.5 `:high`, the same as `slow`.** Without
  it the arbiter falls back to `slow` and gets the same model. Set it anyway:
  `slow` is a global omp role, and setting `review_verify` keeps the arbiter
  fixed when you change `slow` for other work. The config then also says what
  every seat runs on.
- **`review_alt`: Claude Sonnet 5.5 `:high`.** Only the family difference
  from `default` matters. Sonnet reads code well at half the price of Opus,
  so the second verifier does not become a second `slow` seat.
- **`judge`: TypeSafe Jev 1.14.** The best calibrated and the cheapest remote
  decision model, at about $0.07 per 1,000 decisions. A local judge is a
  variation (see [Local judge](#local-judge)).

These picks are reasoned from the OpenRouter catalog and public benchmarks as
of November 2026: Artificial Analysis, Terminal-Bench 4.1, and the code review
boards CodePanel, CodeReviewBench and cross-review. **None of these pairings
has been measured on this skill.** The recorded eval runs do not say which
models they used. Treat this page as advice, and tell us what worked.

### Fallbacks

Unset roles fall through: `spec-claims` and `spec-probe-a` use `default`,
then `slow`; `spec-probe-b` uses `review_alt`, then `default`; `spec-arbiter`
uses `review_verify`, then `slow`. Without `judge` the arbiter decides
duplicates. The report header names every fallback. If `review_alt` is unset,
both verifiers share a model and the cross-examination loses most of its
value.

Every agent lists more than one role on purpose. omp reads an agent whose only
selector is `@default` as "use the lead's model". It passes that model on
without the effort you set on the `default` role, so `default: <model>:low`
would run `spec-claims` at the lead's effort. In a list, `@default` is a normal
role alias and keeps its effort
([#9](https://github.com/janbrennenstuhl/omp-speckit-review/issues/9)).

## Recommended config

```yaml
# ~/.omp/agent/config.yml
# Check the exact model IDs with `omp models`.
modelRoles:
  default:       openrouter/openai/gpt-6.2-sol:medium        # workhorse
  slow:          openrouter/anthropic/claude-opus-5.5:high   # the exception
  review_verify: openrouter/anthropic/claude-opus-5.5:high   # arbiter, same as slow
  review_alt:    openrouter/anthropic/claude-sonnet-5.5:high # second verifier, other family
  judge:         openrouter/typesafe/jev-1.14

retry:
  fallbackChains:
    judge: ["openrouter/google/gemini-decision-1"]

judgment:
  attemptTimeoutMs: 10000
```

Every role is set, so each seat runs on the model you see here and nothing
depends on a fallback. The same config serves branch-review, which adds
`review_security` and `review_fast`; its [models page](https://github.com/janbrennenstuhl/omp-branch-review/blob/main/docs/models.md)
has the full config for both skills. Placeholders with comments are in
[`config/roles.example.yml`](../config/roles.example.yml).

`default` and `slow` are omp's standard roles, so they change other omp work
too. This scheme suits that: everyday work runs on the workhorse, and `slow`
stays for hard calls. To change only this skill, pin single agents with
`task.agentModelOverrides`.

Three rules matter more than any single pick:

1. **Keep `slow` rare.** Do not move a verifier to `slow` to get more
   findings. Raise the effort of `default` first.
2. **Use two families.** `review_alt` and `slow` must differ from `default`.
3. **Do not save on the arbiter.** It decides what you read.

### Why the arbiter shares a family with the second verifier

The arbiter shares the family of the second verifier, not the first. The two
verifiers cross-examine each other, so neither is favored by default, and the
arbiter re-reads the cited line for every finding it keeps. If reports lean
toward verifier B, set `review_alt` to Gemini 4 Hydrogen `:high` for three
families, and compare.

## Variations

Every variation keeps the scheme. It changes efforts and the cheap seats
first, and touches the arbiter last. Each one sets every role.

| Role | Recommended | High stakes | Fastest | Budget |
|---|---|---|---|---|
| `default` | GPT‑6.2 Sol `:medium` | GPT‑6.2 Sol `:high` | GPT‑6.2 Sol `:low` | GPT‑6.2 Sol `:medium` |
| `slow` | Claude Opus 5.5 `:high` | Claude Opus 5.5 `:xhigh` | Claude Opus 5.5 `:medium` | Claude Opus 5.5 `:high` |
| `review_verify` | Claude Opus 5.5 `:high` | Claude Opus 5.5 `:xhigh` | Claude Opus 5.5 `:medium` | Claude Opus 5.5 `:high` |
| `review_alt` | Claude Sonnet 5.5 `:high` | Gemini 4 Carbon `:high` | Claude Sonnet 5.5 `:medium` | Gemini 4 Hydrogen `:medium` |
| `judge` | TypeSafe Jev 1.14 | TypeSafe Jev 1.14 | TypeSafe Jev 1.14, or `judge=off` | TypeSafe Jev 1.14 |

### High stakes

For specs that gate large or high-risk work. The two verifiers and the arbiter
come from three different families, and everyone reasons deeper.

```yaml
modelRoles:
  default:       openrouter/openai/gpt-6.2-sol:high
  slow:          openrouter/anthropic/claude-opus-5.5:xhigh
  review_verify: openrouter/anthropic/claude-opus-5.5:xhigh
  review_alt:    openrouter/google/gemini-4-carbon:high
  judge:         openrouter/typesafe/jev-1.14
```

Gemini 4 Carbon is at an introductory price that is reported to double in
December 2026. Claude Fable 5.2 `:high` is a stronger `slow`, at several times
the cost of Opus 5.5 per task.

### Fastest

Lower effort saves more time than a smaller model.

```yaml
modelRoles:
  default:       openrouter/openai/gpt-6.2-sol:low
  slow:          openrouter/anthropic/claude-opus-5.5:medium
  review_verify: openrouter/anthropic/claude-opus-5.5:medium
  review_alt:    openrouter/anthropic/claude-sonnet-5.5:medium
  judge:         openrouter/typesafe/jev-1.14
```

Run with `judge=off` to skip the judge round trip.

### Budget

Keeps two verifiers from two families and a strong arbiter. The savings come
from the second verifier, not from `slow`: the arbiter is one agent, and a
weak arbiter costs more in wrong findings than it saves.

```yaml
modelRoles:
  default:       openrouter/openai/gpt-6.2-sol:medium
  slow:          openrouter/anthropic/claude-opus-5.5:high
  review_verify: openrouter/anthropic/claude-opus-5.5:high
  review_alt:    openrouter/google/gemini-4-hydrogen:medium
  judge:         openrouter/typesafe/jev-1.14
```

Running with `probes=1` roughly halves the verifier cost, but you lose the
second verifier, the cross-examination and the second family. Do not move
claim extraction to a small model to save: a claim it misses is never
checked.

### One provider only

Keep the split between workhorse and exception inside one provider. You
still get a second independent read, but not a second family. The report
says so.

OpenAI only:

```yaml
modelRoles:
  default:       openrouter/openai/gpt-6.2-sol:medium
  slow:          openrouter/openai/gpt-6.2-astra:high
  review_verify: openrouter/openai/gpt-6.2-astra:high
  review_alt:    openrouter/openai/gpt-6.2-astra:medium
  judge:         openrouter/typesafe/jev-1.14
```

Anthropic only:

```yaml
modelRoles:
  default:       openrouter/anthropic/claude-sonnet-5.5:medium
  slow:          openrouter/anthropic/claude-opus-5.5:high
  review_verify: openrouter/anthropic/claude-opus-5.5:high
  review_alt:    openrouter/anthropic/claude-opus-5.5:medium
  judge:         openrouter/typesafe/jev-1.14
```

Both keep Jev as the judge. OpenAI's own decision model, GPT‑6 Luna
Decisions, is the worst calibrated of the judges (see [Which
judge?](#which-judge)).

### Local judge

winnow:e4b runs on your machine at no API cost, and its calibration is close
to Jev's. It needs a GPU: on a CPU it takes about 4 seconds per answer. With a
local judge, leave the fallback chain empty, so `attemptTimeoutMs` does not
cut its answers short:

```yaml
modelRoles:
  default:       openrouter/openai/gpt-6.2-sol:medium
  slow:          openrouter/anthropic/claude-opus-5.5:high
  review_verify: openrouter/anthropic/claude-opus-5.5:high
  review_alt:    openrouter/anthropic/claude-sonnet-5.5:high
  judge:         <local-provider>/winnow:e4b

retry:
  fallbackChains:
    judge: []
```

Or leave `judge` unset, or run with `judge=off`. The arbiter then decides
every duplicate pair. This costs more arbiter time, and nothing is lost. The
judge was useful for one question only, and only that question is on by
default (see [Status](status.md)).

### Which judge?

The judge's answer decides whether a pair goes to the arbiter, so a judge
that says 100% when it is wrong skips the check that would catch it.
Calibration (ECE, lower is better) matters more than speed here. The numbers
come from public reports, not from runs of this skill.

| Judge | Where | Price | Median latency | ECE | Context |
|---|---|---|---|---|---|
| winnow:e4b | local, through Ollaya | your hardware | 113 ms on an RTX 5090, about 4 s on a CPU | 0.020 to 0.071 | 8K |
| TypeSafe Jev 1.14 | OpenRouter | $0.042/M input | 262 ms | 0.057 | 262K |
| Gemini Decision 1 | OpenRouter | $0.10/M input | 637 ms | 0.136 | 262K |
| GPT‑6 Luna Decisions | OpenRouter | $0.10/M input, output free | 118 ms | 0.242 | 1.05M |

winnow:e4b scores close to Jev (0.724 against 0.738 on a typed-decision set),
but no independent study has checked its numbers yet. One duplicate pair fits
its 8K context. Sources: [OpenRouter model
endpoints](https://openrouter.ai/api/v1/models/typesafe/jev-1.14/endpoints),
[vikawork calibration study](https://github.com/vikawork/decision-models-calibration),
[Orden, Zenodo](https://doi.org/10.5281/zenodo.24243016), [LiteLLM decisions
benchmark](https://docs.litellm.ai/docs/decisions/benchmark), [Ollaya bench
for winnow:e4b](https://bench.ollaya.dev/models/winnow:e4b).

## The models

Prices are OpenRouter list prices per million input and output tokens on
22 November 2026. Check them before you rely on them.

| Model | Family | Context | Price in / out | Fits |
|---|---|---|---|---|
| Claude Fable 5.2 | Anthropic | 1M | $8 / $40 | stronger High stakes `slow` |
| GPT‑6.2 Astra | OpenAI | 1.05M | $8 / $40 | OpenAI-only `slow` |
| Claude Opus 5.5 | Anthropic | 1M | $4 / $20 | `slow` |
| Gemini 4 Carbon | Google | 1M | $2 / $10, introductory | High stakes `review_alt` |
| GPT‑6.2 Sol | OpenAI | 1.05M | $2 / $10, more above 272k input tokens | `default` |
| Claude Sonnet 5.5 | Anthropic | 1M | $2 / $10 | `review_alt`, your session |
| Gemini 4 Hydrogen | Google | 1M | $1.50 / $7.50 | Budget `review_alt` |
| winnow:e4b | local decision model, about 4B effective parameters | 8K | your hardware | local `judge` |
| TypeSafe Jev 1.14 | decision model | 262K | $0.042 / — | `judge` |
| Gemini Decision 1 | Google decision model | 262K | $0.10 / — | fallback `judge` |

Not recommended:

- **GPT‑6 Luna or another small model as a verifier.** They are built for
  short, high-volume tasks. A verifier works for many minutes across many
  files. Luna resolves 15% on Terminal-Bench 4.1, against 61.5% for Sol.
- **A small model at its default effort.** GPT‑6 Luna at default effort found
  6.6% of the bugs on CodeReviewBench. Set the effort explicitly.
- **GPT‑6 Luna Decisions as `judge`.** It is the fastest decision model, but
  the worst calibrated: on BoolQ it gave 100% on 287 of 396 answers and was
  wrong on 17. Overconfident "same problem" answers skip the arbiter.
- **winnow:12b as `judge`.** It is larger than e4b but worse calibrated
  (ECE 0.141).
- **A general chat model as `judge`.** The judge must answer typed questions
  with probabilities. omp's judge role is meant for decision models. A
  general model may work, but this has not been tested.

## Judge settings

By default the judge answers one question: are these two findings the same
problem? It gives a probability, never raises or deletes a finding, and
uncertain answers go to the arbiter. In the one run measured, this was the
only question where the judge agreed with the rest of the review.

`judge=full` adds two experimental questions: is this change cross-cutting,
and do these lines support this finding. In that run, the first said yes to
everything. The second called 11 of 19 candidates unrelated that the arbiter
then confirmed in the code. Both ask about things a model without the
repository cannot see.

### Judge load

A local model serves a few requests at a time. omp's `judgeBatch` sends up to
32 at once unless the caller lowers it. The skill therefore:

- sends at most `judge-concurrency` requests at a time (default 2), in chunks
  of 16, after one warm-up call;
- backs off to one request at a time when calls fail, then stops asking and
  lets the arbiter decide;
- settles by rule what needs no judge, and keeps every question short;
- asks at most 100 questions per run.

If judge calls still time out:

1. Run with `judge-concurrency=1`.
2. Give your model server at least as many parallel slots as the concurrency.
3. If you configured a fallback chain for `judge`, raise
   `judgment.attemptTimeoutMs`. See the notes in
   [`config/roles.example.yml`](../config/roles.example.yml).
4. Run with `judge=off`.

`judge.json` in the run directory records every judge call and whether it
failed.
