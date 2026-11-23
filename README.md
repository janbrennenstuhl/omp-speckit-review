<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.png">
  <img alt="speckit-review: Find what breaks before anyone writes the code." src=".github/assets/banner-light.png" width="100%">
</picture>

A spec review for [Spec Kit](https://github.com/github/spec-kit) that checks
`spec.md`, `plan.md` and `tasks.md` against the repository they will change,
and cites the line.

[![version](https://img.shields.io/badge/version-0.1.0-a5435a?style=flat-square&labelColor=212529)](CHANGELOG.md)
[![status](https://img.shields.io/badge/status-experimental-925a25?style=flat-square&labelColor=212529)](docs/status.md)
[![license](https://img.shields.io/badge/license-MIT-565b62?style=flat-square&labelColor=212529)](LICENSE.md)
[![omp plugin](https://img.shields.io/badge/omp-plugin-376479?style=flat-square&labelColor=212529)](docs/installation.md#1-the-omp-plugin)
[![Spec Kit extension](https://img.shields.io/badge/Spec%20Kit-extension-376479?style=flat-square&labelColor=212529)](docs/installation.md#3-the-spec-kit-extension-optional)
[![read-only](https://img.shields.io/badge/review-read--only-3b694c?style=flat-square&labelColor=212529)](docs/how-it-works.md#three-rules)
[![models](https://img.shields.io/badge/models-any%2C%20via%20roles-565b62?style=flat-square&labelColor=212529)](docs/models.md)

[Quick start](#quick-start) ·
[How it works](docs/how-it-works.md) ·
[Models](docs/models.md) ·
[Usage](docs/usage.md) ·
[Spec Kit](docs/spec-kit.md)

<sub>By [Jan Brennenstuhl](https://www.janbrennenstuhl.eu) · Sibling skill: [branch-review](https://github.com/janbrennenstuhl/omp-branch-review)</sub>

</div>

---

## Where it fits

Two read-only review gates for Spec Kit on
[oh-my-pi](https://github.com/can1357/oh-my-pi) (omp). **speckit-review checks
the plan before you build.** [branch-review](https://github.com/janbrennenstuhl/omp-branch-review)
checks the build before you merge.

```mermaid
flowchart LR
    S[specify] --> P[plan] --> T[tasks] --> SR[speckit-review] --> I[implement] --> C[converge] --> BR[branch-review] --> PR[pull request]
    classDef here fill:#f3e3e7,stroke:#a5435a,stroke-width:2.5px,color:#1c2024
    classDef gate stroke:#82878c,stroke-dasharray:5 5
    class SR here
    class BR gate
```

## Why

`speckit-analyze` checks that spec, plan and tasks agree **with each other**.
Nothing checks that they agree **with the code**. So a spec can pass every
check and still:

- describe an existing API with field names it does not have;
- change an application-wide setting and break a feature it never mentions;
- carry two requirements that contradict each other for a real input;
- plan a test that cannot fail, or one the harness cannot run;
- leave open a decision that the project's own rules could close today.

A careful human reviewer finds these by opening the code. **speckit-review
does the same, and every finding must cite the line.**

## Quick start

**1. Install the omp plugin**

```sh
git clone https://github.com/janbrennenstuhl/omp-speckit-review
omp plugin link ./omp-speckit-review
```

The plugin is called `omp-speckit-review`. The skill it provides is
`speckit-review`, so you invoke it as `/skill:speckit-review`.

**2. Choose your models.** Add the roles to `~/.omp/agent/config.yml`:

```yaml
modelRoles:
  slow:          openai/gpt-6.2-sol:high            # first verifier
  review_alt:    anthropic/claude-opus-5-5:high     # second verifier, other family
  review_verify: anthropic/claude-opus-5-5:high     # arbiter
  default:       anthropic/claude-sonnet-5-5:medium # claim extraction
  judge:         <local-provider>/winnow:e4b        # optional, local
```

Check the names with `omp models`. Why these, and cheaper setups:
[Models](docs/models.md).

**3. Review a feature.** On the feature branch of a Spec Kit project:

```
/skill:speckit-review
```

**Optional: hook it into Spec Kit.** In the project:

```sh
specify extension add --dev <path to the clone>/extension
```

Now `/speckit.tasks` ends by offering the review. You decide each time.

Full steps, the fallback installer and removal:
[Installation](docs/installation.md).

## What you get

Findings you can paste straight into the spec pull request:

```markdown
### F1 · blocker · New rate-limit header breaks the export job
`specs/123-orders/spec.md:301`
> Every response MUST carry `Retry-After` when the limit is reached.

The export job treats any `Retry-After` as a fatal upstream error and aborts
the batch. Evidence: `jobs/export.py:88` (raises on the header).

**Change:** Exempt the internal export client, or change the job to back off.
proposed · found by a, b · agreed
```

- **Evidence or it is a question.** A finding needs the spec line and a
  `path:line` in the code that collides with it. No generic advice.
- **Two models, cross-examined.** Two verifiers from different model
  families check blind, then each tries to disprove the other.
- **Shows what held.** The report lists the statements that were checked and
  are correct, so you see what was covered.
- **Read-only.** Writes only to its own run directory. Never edits, commits
  or comments.
- **Fits your Spec Kit flow.** An optional hook offers the review right after
  `/speckit.tasks`.
- **Degrades, never fails.** Missing a second model, a judge or a plan? It
  runs what it can and says what it skipped.

## How it works

```mermaid
flowchart LR
    A["spec.md<br/>plan.md<br/>tasks.md"] --> C["Extract claims"]
    C --> PA["Verifier A<br/>reads the code"]
    C --> PB["Verifier B<br/>reads the code"]
    PA --> X["Cross-examine"]
    PB --> X
    X --> R["Arbiter<br/>re-checks and rates"]
    R --> O["report.md"]
```

1. **Extract.** Every checkable statement in the artifacts becomes a claim.
2. **Verify.** Two verifiers check the claims against the repository, blind to
   each other, across five passes: ground truth, blast radius, semantics,
   feasibility, and governance.
3. **Cross-examine.** A finding only one verifier raised goes to the other,
   with the task to disprove it from the code.
4. **Arbitrate.** The arbiter runs the intent pass, re-checks what is
   contested, sets severity and writes the report.

More: [How it works](docs/how-it-works.md) · [Design](docs/design.md).

## Usage

```text
/skill:speckit-review                                  # review the feature of the current branch
/skill:speckit-review specs/123-my-feature probes=1    # one feature, one verifier
/skill:speckit-review focus="the session cache" passes=ground-truth,blast-radius
/skill:speckit-review judge=off out=./review-123
/skill:speckit-review-feedback F2 wrong: <why>, F5 noise    # feedback per finding
```

With the Spec Kit extension, `/speckit.spec-review.run` takes the same
arguments. All arguments and defaults: [Usage](docs/usage.md).

## Recommended models

| Role | Job | Start with |
|---|---|---|
| `slow` | First verifier, and arbiter if `review_verify` is unset | GPT‑6.2 Sol |
| `review_alt` | Second verifier, another family | Claude Opus 5.5 |
| `review_verify` | Arbiter. Optional | Claude Opus 5.5 |
| `default` | Claim extraction | Claude Sonnet 5.5 |
| `judge` | Duplicate detection, optional | winnow:e4b, local |

These are starting points reasoned from public benchmarks, not measured
results. Best results, Fastest, Budget and single-provider setups are in
[Models](docs/models.md).

## Status

**v0, experimental.** It runs end to end on omp. On the one eval case so far,
a run found five of the eight problems a human reviewer had found, plus eight
more correct findings. One case proves little. What is confirmed and what is
not: [Status](docs/status.md).

## Documentation

| Page | Read it to |
|---|---|
| [Installation](docs/installation.md) | Install the plugin, the fallback script or the Spec Kit extension |
| [Spec Kit](docs/spec-kit.md) | See where the review fits next to `speckit-analyze` and `speckit-converge` |
| [Models](docs/models.md) | Choose a model for each role, and tune the judge |
| [Usage](docs/usage.md) | Use every argument, read the report, know what it costs |
| [How it works](docs/how-it-works.md) | Understand claims, passes and cross-examination |
| [Status](docs/status.md) | See what is confirmed, measured and still open |
| [Design](docs/design.md) | Learn why it is built this way |

## FAQ

<details>
<summary><b>Does it change my repository?</b></summary>

No. It writes only to a run directory under your temp directory, or to
`out=<dir>` if you give one. It never edits a tracked file, commits, pushes or
comments on a pull request.

</details>

<details>
<summary><b>Does it replace <code>speckit-analyze</code>?</b></summary>

No. `speckit-analyze` checks the artifacts against each other. This review
checks them against the code and does not repeat that work. Run both.

</details>

<details>
<summary><b>How long does it take, and what does it cost?</b></summary>

A run with two verifiers took about 35 minutes on the eval case. Cost has not
been measured. Start with `probes=1` on a small feature.

</details>

<details>
<summary><b>Do I need two model providers?</b></summary>

No. With one provider you get a second independent read, but not a second
model family. With `probes=1` you get one verifier. The report says which
parts ran.

</details>

<details>
<summary><b>Can I use it without omp?</b></summary>

Not today. The skill relies on omp's subagents, model roles and judge.

</details>

## Sibling skill

**[branch-review](https://github.com/janbrennenstuhl/omp-branch-review)** reviews the
code your branch built, before you open the pull request. Six reviewers read
the change, and a verifier tries to refute every finding. Run it after
`/speckit.implement` and `/speckit.converge`.

## Contributing

Bug reports, false-positive reports, and pull requests are welcome. Start with
[CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md). Report security problems in private, as
described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE.md) © Jan Brennenstuhl
