# speckit-review

A review skill for [Spec Kit](https://github.com/github/spec-kit) features,
built for [oh-my-pi](https://github.com/can1357/oh-my-pi) (omp). It reviews
`spec.md`, `plan.md` and `tasks.md` **against the repository they will change**,
before anyone implements them.

It answers one question: *if the team implements this feature exactly as
written, what goes wrong?*

> **Status: v0, not yet run.** The skill, the agents and the eval harness were
> written without access to an omp runtime. The harness's own tests pass and
> the first case is verified, but no review has been run and no number has
> been measured. The first run is the test. See [Known gaps](#known-gaps).

## Why

`speckit-analyze` checks that spec, plan and tasks agree with each other.
`speckit-converge` checks what is still unbuilt. Neither checks the artifacts
against the code. So a spec can pass both and still:

- describe an existing API with field names it does not have;
- change an application-wide setting and break a feature the spec never mentions;
- carry two requirements that contradict each other for a real input;
- plan a test that cannot fail, or one the harness cannot run;
- leave a decision open that the project's own rules could close today.

A human reviewer finds these by opening the code. This skill does the same,
and it must cite the line.

## How it works

The unit of work is a **claim**: one statement in the artifacts that can be
true or false. The skill extracts the claims once, then checks them.

| Step | Who | omp model role | What happens |
|---|---|---|---|
| 1 | lead (your session) | current model | Resolves the feature directory, head and base |
| 2 | `spec-claims` agent | `default` | Extracts every claim from the artifacts, without reading code |
| 3 | lead | `judge` | Tags which changes are cross-cutting |
| 4 | `spec-probe-a`, `spec-probe-b` | `reviewa`, `reviewb` | Two verifiers on different models check the claims against the repository, blind to each other |
| 5 | lead and both probes | `judge`, `reviewa`, `reviewb` | Merges duplicates; each probe tries to disprove the other's findings; an evidence gate sorts what is left |
| 6 | `spec-arbiter` agent | `slow` | Runs the intent pass, re-checks contested findings, sets severity, writes the report |

The probes run five passes; the arbiter runs the first:

| Pass | Question |
|---|---|
| Intent and fit | Is this the right change, and does it fit the project? |
| Ground truth | Is what the artifacts say about today true? |
| Blast radius | What else changes when this is implemented as written? |
| Semantics | Do the rules agree with each other for real inputs? |
| Feasibility | Can the tasks be carried out, and do the checks prove anything? |
| Governance and hygiene | What is still open, and is the document fit to be the record? |

Three rules hold throughout:

- **Evidence or question.** A finding needs the artifact line and a
  `path:line` that collides with it. Otherwise it is a question.
- **Read-only.** The skill writes only to its run directory.
- **Report what held.** The report lists the statements that were checked and
  are correct, so you can see what the review covered.

## Install

Requires omp and git. The eval harness also needs Python 3.9+.

There are two parts. The **omp plugin** holds the skill and the four agents
and is installed once per user. The **Spec Kit extension** is optional. It
adds a command and a hook to a Spec Kit project.

### The omp plugin

```sh
git clone https://github.com/jbspeakr/speckit-review
omp plugin link ./speckit-review
```

`omp plugin link` links the clone into omp's plugin directory, so `git pull`
updates the plugin. omp loads `skills/` and `agents/` from it. Check the
result with `omp plugin list`. Remove it with `omp plugin uninstall
speckit-review`.

Without the plugin system, `./install.sh` links the skill and agents into
`~/.omp/agent/` instead. Options: `--copy`, `--dir <path>` (another omp agent
directory or profile), `--uninstall`, `--dry-run`. Use the plugin or the
script, not both: two copies of the skill make omp rename one of them.

### The Spec Kit extension (optional)

In a Spec Kit project that uses the omp integration
(`specify integration install omp`):

```sh
specify extension add --dev <path to the clone>/extension
```

This adds `/speckit.spec-review.run` and registers an **optional**
`after_tasks` hook. When `/speckit.tasks` finishes, Spec Kit offers the
review, and you decide. It does not run unasked, because it is expensive.
Decline and run `/speckit.spec-review.run` later in a fresh session if you
want a clean context. The command passes its arguments to the skill.

## Configure the model roles

The skill names roles, never models. Merge
[`config/roles.example.yml`](config/roles.example.yml) into
`~/.omp/agent/config.yml` and fill in your model IDs:

| Role | Used by | Recommendation |
|---|---|---|
| `reviewa` | `spec-probe-a` | Your strongest model for reading code. Falls through to `slow` when unset |
| `reviewb` | `spec-probe-b` | A model from a **different family** than `reviewa`. Falls through to `default` when unset |
| `slow` | `spec-arbiter` | A model you trust with judgment |
| `judge` | routing, merging, evidence gate | A fast decision model, local if you have one. Optional |
| `default` | `spec-claims` | Your normal model |

Everything degrades instead of failing. Without `reviewb` you get one model
family. Without `judge`, every candidate goes to the arbiter. Without
subagents, the session runs the passes itself. The report header names each
degraded part.

The judge only decides between fixed answers with a probability: is this
change cross-cutting, are these two findings the same problem, do these lines
support this finding. It never raises or deletes a finding. Uncertain answers
go to the arbiter.

## Use

In a repository that uses Spec Kit, on the feature branch:

```
/skill:speckit-review
/skill:speckit-review specs/123-my-feature probes=1
/skill:speckit-review focus="the session cache" passes=ground-truth,blast-radius
```

| Argument | Default | Meaning |
|---|---|---|
| feature directory | resolved the way Spec Kit resolves it | The feature to review |
| `base=<commit>` | merge base with the default branch | The commit that holds the existing behavior |
| `probes=1` or `2` | `2` | One verifier is cheaper and skips the cross-examination |
| `passes=<list>` | all that apply | Limit the review to some passes |
| `focus="<text>"` | none | Where to look first. Never removes a pass |
| `out=<dir>` | a new directory under the temp directory | Where the run's files go |

The review adapts to what exists. With only `spec.md` it runs intent, ground
truth, semantics and governance. Blast radius gets better with `plan.md`, and
feasibility needs `plan.md` or `tasks.md`.

With the Spec Kit extension, use `/speckit.spec-review.run` with the same
arguments.

A good place in the cycle: after `/speckit.tasks`, when all three artifacts
exist, and before you open the spec pull request. The extension's hook offers
it at that point. The review does not repeat `speckit-analyze`, so the two
can run in either order.

### Output

The report is printed in the session. The run directory holds:

| File | Content |
|---|---|
| `report.md` | The review: verdict, findings ready to paste as review comments, questions, what held, what was not checked |
| `findings.json` | The same, machine-readable ([schema](evals/schema/findings.schema.json)) |
| `claims.json` | Every extracted claim with its line |
| `probe-a.json`, `probe-b.json` | Each verifier's candidates, before merging |
| `candidates.json`, `judge.json` | The merged candidates and every judge answer |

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

## Evals

`evals/` holds a harness that runs the skill blind on pinned commits where a
human reviewed a spec, and compares the findings. See
[evals/README.md](evals/README.md).

```sh
python3 evals/eval.py run aib-510-service-icons --runs 3
python3 evals/eval.py summary
```

## Known gaps

- **Nothing has been run on omp.** Check these first; each was written from
  the omp documentation, not from a run:
  - custom role aliases in agent frontmatter (`model: "@reviewa, @slow"`);
  - `skill://speckit-review/references/...` paths read from inside a subagent;
  - `omp plugin link` of this repository. The omp source shows that a linked
    package with an `omp` field in `package.json` contributes `skills/` and
    `agents/`, and keeps the agents' `model` selectors. It was read, not run;
  - whether omp follows the symlinked agent files of `install.sh` (use
    `./install.sh --copy` if not);
  - the `judge` and `judgeBatch` calls in the eval tool with your judge model;
  - the headless flags the harness uses: `-p --mode json --no-session --max-cost`.
- **The Spec Kit extension has not been installed.** The tests check
  `extension/extension.yml` against the rules of Spec Kit's manifest validator,
  but `specify extension add --dev` has not been run. Not checked: that the
  command lands in `.omp/commands/`, that the hook prompt appears after
  `/speckit.tasks`, and that the command can read `skill://speckit-review`.
- **One eval case, no control, no holdout.** Any number from it is an anecdote.
- **Judge thresholds are not calibrated.**
- **Cost is unknown.** Two verifiers read a large part of the repository. Start
  with `probes=1` and a cost cap.

## Repository layout

```
package.json            omp plugin manifest
skills/speckit-review/  SKILL.md and references/ (claims, passes, judge, report)
agents/                 spec-claims, spec-probe-a, spec-probe-b, spec-arbiter
extension/              Spec Kit extension: one command and the after_tasks hook
config/                 example model roles
evals/                  harness, cases, schema, tests
docs/design.md          why it is built this way, and what is next
install.sh              fallback installer without the plugin system
```

## License

No license has been chosen yet. Until one is added, all rights are reserved.
