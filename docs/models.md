# Models

[← Back to README](../README.md)

The skill names **roles**, never models. You pick a model for each role once,
in your omp config. This page says what each role does, what it needs, and
which models to start with.

The first verifier has no custom role. It uses omp's standard `slow` role, so
a config that sets nothing still gives a full review. Custom roles exist only
for seats that should differ from `slow` on purpose. They start with
`review_`, and [branch-review](https://github.com/jbspeakr/omp-branch-review)
uses the same names for the same seats, so one config serves both skills.

## The roles

| Role | Used by | What it does | What matters |
|---|---|---|---|
| your session | the lead | Resolves the feature, dispatches the agents, merges results | Follows a long procedure reliably |
| `default` | `spec-claims` | Extracts every checkable statement from the artifacts. It reads no code | Careful reading of long text. A claim it misses is never checked |
| `slow` (standard) | `spec-probe-a`, and `spec-arbiter` unless `review_verify` is set | Checks the claims against the repository and cites `path:line`. As arbiter, runs the intent pass, re-checks contested findings in the code, sets severity, writes the report | The strongest code reader you have. This is where findings come from, and the arbiter decides what you read |
| `review_alt` | `spec-probe-b` | Does the same check, blind to the first verifier. Then tries to disprove the first verifier's findings | A **different model family** than `slow`. Its value is that it makes different mistakes |
| `review_verify` | `spec-arbiter` | Optional. Moves the arbiter off `slow` | Judgment. Set it when the arbiter should not share a family with the first verifier |
| `judge` | the lead | Answers one typed question: are these two findings the same problem? | Fast and cheap. A local decision model fits. Optional |

Unset roles fall through: `spec-probe-a` uses `slow`, then `default`;
`review_alt` falls to `default`; `review_verify` falls to `slow`. Without
`judge` the arbiter decides duplicates. The report header names every
fallback.

## Recommended setup

These are starting points from the models listed below. **None of these
pairings has been measured.** The recorded eval runs do not say which models
they used. Treat this page as advice, and tell us what worked.

| Role | Model | Thinking | Why |
|---|---|---|---|
| `slow` | **Claude Opus 5.5** | high | The strongest code reader in this list. The first verifier reads a lot of code and must quote the exact line. The arbiter needs the best judgment you have and re-reads the code for every contested finding |
| `review_alt` | **GPT‑6.2 Sol** | high | A strong coding model from another family. Two verifiers that share a family tend to miss the same things |
| `review_verify` | unset | — | The arbiter stays on `slow`. See below for when to set it |
| `default` | **Claude Sonnet 5.5** | medium | Claim extraction is careful reading at volume, often 200 to 300 claims. Sonnet is fast and half the price of Opus |
| `judge` | **winnow:e4b**, local | — | A small decision model built for typed answers with a probability. It runs locally at no API cost |
| your session | Claude Sonnet 5.5 or Opus 5.5 | — | The lead follows the playbook and merges. Sonnet is enough; use Opus if runs stop early |

```yaml
# ~/.omp/agent/config.yml
# Check the exact provider and model names with `omp models`.
modelRoles:
  slow:       anthropic/claude-opus-5-5:high
  review_alt: openai/gpt-6.2-sol:high
  default:    anthropic/claude-sonnet-5-5:medium
  judge:      <local-provider>/winnow:e4b

retry:
  fallbackChains:
    judge: []
```

The full example with comments is in
[`config/roles.example.yml`](../config/roles.example.yml).

### The arbiter and the first verifier share a family

In the setup above, the first verifier and the arbiter both run on `slow`. The
arbiter could favor the first verifier's findings. Two rules limit this. A
finding needs a cited line that the arbiter re-reads, and a dropped finding
needs a written reason. If the reports still lean toward verifier A, set
`review_verify` to GPT‑6.2 Sol and compare.

## Other setups

### Lower cost

```yaml
modelRoles:
  slow:    anthropic/claude-sonnet-5-5:high
  default: openai/gpt-6-luna:medium
  judge:   <local-provider>/winnow:e4b
```

Run with `probes=1`. You get one verifier, no cross-examination and no second
family. GPT‑6 Luna is cheap enough for extraction. Check `claims.json` once:
if obvious statements are missing, move `default` back to Sonnet.

### One provider only

Use the strongest model for `slow`, and a second model of the same provider
for `review_alt`, such as Opus 5.5 with Sonnet 5.5, or GPT‑6.2 Sol
with GPT‑6 Luna. You still get a second independent read, but not a second
family. The report says so.

### No local GPU

Leave `judge` unset, or run with `judge=off`. The arbiter then decides every
duplicate pair. This costs more arbiter time, and nothing is lost. The judge
was useful for one question only, and only that question is on by default
(see [Status](status.md)).

## The models

Prices are per million input and output tokens, as listed in November 2026.
Check them before you rely on them.

| Model | Family | Context | Price in / out | Fits |
|---|---|---|---|---|
| Claude Opus 5.5 | Anthropic | 1M | $4 / $20 | `slow` |
| Claude Sonnet 5.5 | Anthropic | 1M | $2 / $10 | `default`, your session, lower-cost `slow` |
| GPT‑6.2 Sol | OpenAI | 1.05M | about $2 / $10, not confirmed | `review_alt`, `review_verify` |
| GPT‑6 Luna | OpenAI | 1.05M | $0.10 / $0.50 | lower-cost `default` |
| winnow:e4b | local decision model, about 4B effective parameters | — | your hardware | `judge` |

Not recommended:

- **GPT‑6 Luna as a verifier.** It is built for short, high-volume tasks. A
  verifier works for many minutes across many files.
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
