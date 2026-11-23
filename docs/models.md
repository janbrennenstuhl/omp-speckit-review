# Models

[← Back to README](../README.md)

The skill names **roles**, never models. You pick a model for each role once,
in your omp config. This page says what each role does, what it needs, and
which models to start with.

The first verifier has no custom role. It uses omp's standard `slow` role, so
a config that sets nothing still gives a full review. Custom roles exist only
for seats that should differ from `slow` on purpose. They start with
`review_`, and [branch-review](https://github.com/janbrennenstuhl/omp-branch-review)
uses the same names for the same seats, so one config serves both skills.

## The roles

| Role | Used by | What it does | What matters |
|---|---|---|---|
| your session | the lead | Resolves the feature, dispatches the agents, merges results | Follows a long procedure reliably |
| `default` | `spec-claims`, then `slow` | Extracts every checkable statement from the artifacts. It reads no code | Careful reading of long text. A claim it misses is never checked |
| `slow` (standard) | `spec-probe-a`, and `spec-arbiter` unless `review_verify` is set | Checks the claims against the repository and cites `path:line`. As arbiter, runs the intent pass, re-checks contested findings in the code, sets severity, writes the report | The strongest code reader you have. This is where findings come from, and the arbiter decides what you read |
| `review_alt` | `spec-probe-b` | Does the same check, blind to the first verifier. Then tries to disprove the first verifier's findings | A **different model family** than `slow`. Its value is that it makes different mistakes |
| `review_verify` | `spec-arbiter` | Optional. Moves the arbiter off `slow` | Judgment. Set it when the arbiter should not share a family with the first verifier |
| `judge` | the lead | Answers one typed question: are these two findings the same problem? | Fast and cheap. A local decision model fits. Optional |

Unset roles fall through: `spec-probe-a` uses `slow`, then `default`;
`spec-claims` uses `default`, then `slow`; `review_alt` falls to `default`;
`review_verify` falls to `slow`. Without
`judge` the arbiter decides duplicates. The report header names every
fallback.

## Recommended setup

These picks are reasoned from the OpenRouter catalog and public benchmarks as
of November 2026: Artificial Analysis, Terminal-Bench 4.1, and the code review
boards CodePanel, CodeReviewBench and cross-review. **None of these pairings
has been measured on this skill.** The recorded eval runs do not say which
models they used. Treat this page as advice, and tell us what worked.

| Role | Model | Thinking | Why |
|---|---|---|---|
| `slow` | **GPT‑6.2 Sol** | high | The first verifier reads a lot of code and must quote the exact line. On public review benchmarks GPT‑6.1 Sol is level with Opus 5.5 (89% against 90% of bugs caught on CodePanel) with fewer false alarms, and Sol uses far fewer tokens per agentic task |
| `review_alt` | **Claude Opus 5.5** | high | The strongest code reader from the other family. Two verifiers that share a family tend to miss the same things |
| `review_verify` | **Claude Opus 5.5** | high | The arbiter needs the best judgment you have and re-reads the code for every contested finding. It is one agent, so a strong model costs little. Published cross-model studies found Claude the better checker of OpenAI output than the reverse |
| `default` | **Claude Sonnet 5.5** | medium | Claim extraction is careful reading at volume, often 200 to 300 claims. Sonnet is fast and half the price of Opus |
| `judge` | **winnow:e4b**, local through Ollaya | — | A small decision model built for typed answers with a probability. It runs locally at no API cost, and its calibration is close to the best remote decision model. Without a GPU, use TypeSafe Jev 1.14 (see [No local GPU](#no-local-gpu)) |
| your session | Claude Sonnet 5.5 or Opus 5.5 | — | The lead follows the playbook and merges. Sonnet is enough; use Opus if runs stop early |

```yaml
# ~/.omp/agent/config.yml
# Check the exact provider and model names with `omp models`.
modelRoles:
  slow:          openai/gpt-6.2-sol:high
  review_alt:    anthropic/claude-opus-5-5:high
  review_verify: anthropic/claude-opus-5-5:high
  default:       anthropic/claude-sonnet-5-5:medium
  judge:         <local-provider>/winnow:e4b

retry:
  fallbackChains:
    judge: []
```

The full example with comments is in
[`config/roles.example.yml`](../config/roles.example.yml). The same roles mean
the same seats in [branch-review](https://github.com/janbrennenstuhl/omp-branch-review),
so one config serves both skills.

`slow` and `default` are omp's standard roles, so setting them changes other
omp work too. To change only this skill, pin `spec-probe-a` and `spec-claims`
with `task.agentModelOverrides`.

Every agent lists more than one role on purpose. omp reads an agent whose only
selector is `@default` as "use the lead's model". It passes that model on
without the effort you set on the `default` role, so `default: <model>:low`
would run `spec-claims` at the lead's effort. In a list, `@default` is a normal
role alias and keeps its effort
([#9](https://github.com/janbrennenstuhl/omp-speckit-review/issues/9)).

### Why the arbiter has its own role here

The arbiter shares the family of the second verifier, not the first. The two
verifiers cross-examine each other, so neither is favored by default, and the
arbiter re-reads the cited line for every finding it keeps. If reports lean
toward verifier B, set `review_verify` to GPT‑6.2 Astra and compare.

## Other setups

| Role | Best results | Fastest | Budget |
|---|---|---|---|
| `slow` | Claude Fable 5.2 `:high` | GPT‑6.2 Sol `:medium` | GPT‑6.2 Sol `:medium` |
| `review_alt` | Gemini 4 Carbon `:high` | Claude Sonnet 5.5 `:medium` | Gemini 4 Hydrogen `:medium` |
| `review_verify` | GPT‑6.2 Astra `:xhigh` | Claude Opus 5.5 `:medium` | GPT‑6.2 Sol `:high` |
| `default` | Claude Opus 5.5 `:medium` | Claude Haiku 5.5 `:medium` | Claude Haiku 5.5 `:high` |

### Best results

For specs that gate large or high-risk work. The two verifiers and the arbiter
come from three different families.

```yaml
modelRoles:
  slow:          anthropic/claude-fable-5-2:high
  review_alt:    google/gemini-4-carbon:high
  review_verify: openai/gpt-6.2-astra:xhigh
  default:       anthropic/claude-opus-5-5:medium
  judge:         <local-provider>/winnow:e4b
```

Fable 5.2 costs several times as much as Opus 5.5 per task. If that is too
much, use Opus 5.5 at `xhigh` for `slow`. Gemini 4 Carbon is at an
introductory price that is reported to double in December 2026.

### Fastest

Lower effort saves more time than a smaller model.

```yaml
modelRoles:
  slow:          openai/gpt-6.2-sol:medium
  review_alt:    anthropic/claude-sonnet-5-5:medium
  review_verify: anthropic/claude-opus-5-5:medium
  default:       anthropic/claude-haiku-5-5:medium
```

Run with `judge=off` to skip the judge round trip.

### Budget

Keeps two verifiers from two families. The arbiter shares a family with the
first verifier here; it still re-reads every cited line.

```yaml
modelRoles:
  slow:          openai/gpt-6.2-sol:medium
  review_alt:    google/gemini-4-hydrogen:medium
  review_verify: openai/gpt-6.2-sol:high
  default:       anthropic/claude-haiku-5-5:high
```

Check `claims.json` once: if obvious statements are missing, move `default`
back to Sonnet. Running with `probes=1` roughly halves the verifier cost, but
you lose the second verifier, the cross-examination and the second family.

### One provider only

Use the strongest model for `slow`, and a second model of the same provider
for `review_alt`, such as Opus 5.5 with Sonnet 5.5, or GPT‑6.2 Sol
with GPT‑6.2 Astra. You still get a second independent read, but not a second
family. The report says so.

### No local GPU

winnow:e4b takes about 4 seconds per answer on a CPU, so use a remote
decision model instead. TypeSafe Jev 1.14 on OpenRouter is the best calibrated
and the cheapest of the three, at about $0.07 per 1,000 decisions. A remote
judge can have a native fallback:

```yaml
modelRoles:
  judge: typesafe/jev-1.14

retry:
  fallbackChains:
    judge: ["google/gemini-decision-1"]

judgment:
  attemptTimeoutMs: 10000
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
| Claude Fable 5.2 | Anthropic | 1M | $8 / $40 | Best results `slow` |
| GPT‑6.2 Astra | OpenAI | 1.05M | $8 / $40 | Best results `review_verify` |
| Claude Opus 5.5 | Anthropic | 1M | $4 / $20 | `review_alt`, `review_verify` |
| Gemini 4 Carbon | Google | 1M | $2 / $10, introductory | Best results `review_alt` |
| GPT‑6.2 Sol | OpenAI | 1.05M | $2 / $10, more above 272k input tokens | `slow`, lower-cost `review_verify` |
| Claude Sonnet 5.5 | Anthropic | 1M | $2 / $10 | `default`, your session, faster `review_alt` |
| Gemini 4 Hydrogen | Google | 1M | $1.50 / $7.50 | lower-cost `review_alt` |
| Claude Haiku 5.5 | Anthropic | 1M | $0.10 / $0.50, more above 100k input tokens | lower-cost `default` |
| winnow:e4b | local decision model, about 4B effective parameters | 8K | your hardware | `judge` |
| TypeSafe Jev 1.14 | decision model | 262K | $0.042 / — | `judge` without a GPU |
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
