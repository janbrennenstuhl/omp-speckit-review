# speckit-review

A review skill for [Spec Kit](https://github.com/github/spec-kit) features,
built for [oh-my-pi](https://github.com/can1357/oh-my-pi) (omp). It reviews
`spec.md`, `plan.md` and `tasks.md` **against the repository they will change**,
before anyone implements them.

It answers one question: *if the team implements this feature exactly as
written, what goes wrong?*

> **Status: v0.** The skill runs end to end on omp, headless, with both
> verifiers, the judge and the arbiter. Two eval runs on one case are recorded
> in [evals/README.md](evals/README.md#results-so-far). In the second, it
> reported five of the eight problems a human reviewer had found, and eight
> further findings that were checked against the code and are correct. That
> is one run on the case the passes were written after; it proves little.
> See [Known gaps](#known-gaps).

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
| 3 | lead | none by default | Keeps the extractor's tags for cross-cutting changes |
| 4 | `spec-probe-a`, `spec-probe-b` | `reviewa`, `reviewb` | Two verifiers on different models check the claims against the repository, blind to each other |
| 5 | lead and both probes | `judge`, `reviewa`, `reviewb` | Merges duplicates, with the judge deciding the pairs that rules leave open; each probe tries to disprove the other's findings |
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

Requires omp and git. The fallback script needs bash, and the eval harness
needs Python 3.9+.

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

Without the plugin system, `./install.sh` links the skill into
`~/.omp/agent/skills/speckit-review` and the four agents into
`~/.omp/agent/agents/` instead. Options: `--copy` copies instead of linking,
`--dir <path>` targets another omp agent directory or profile, `--uninstall`
removes what the script installed, `--dry-run` shows what would happen. Use
the plugin or the script, not both: two copies of the skill make omp rename
one of them.

The script replaces an existing link, for example one left by another clone of
this repository. It stops when a real file or directory is in the way, such as
a manual copy of the skill. Run `./install.sh --force` then: it moves what is
in the way to `~/.omp/agent/.speckit-review-backup/` and installs the link.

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
| `judge` | deciding whether two findings are the same problem | A fast decision model, local if you have one. Optional |
| `default` | `spec-claims` | Your normal model |

Everything degrades instead of failing. Without `reviewb` you get one model
family. Without `judge`, every candidate goes to the arbiter. Without
subagents, the session runs the passes itself. The report header names each
degraded part.

By default the judge answers one question: are these two findings the same
problem? It gives a probability, never raises or deletes a finding, and
uncertain answers go to the arbiter. That is the one job where a decision
model's answers agreed with the rest of the review when measured.

`judge=full` adds two experimental questions: is this change cross-cutting,
and do these lines support this finding. In the one run measured, the first
said yes to everything it was asked, and the second called 11 of 19 candidates
unrelated that the arbiter then confirmed in the code. Both ask about things a
model without the repository cannot see. They stay available so they can be
measured again with other judge models.

### Judge load

A local judge model serves a few requests at a time, and omp's `judgeBatch`
sends up to 32 at once unless the caller lowers it. The skill therefore:

- sends at most `judge-concurrency` requests at a time (default 2), in chunks
  of 16, after one warm-up call;
- backs off to one request at a time when calls fail, then stops asking and
  lets the arbiter decide, instead of retrying in a loop;
- settles by rule what needs no judge, and keeps every state short;
- asks at most 100 states per run.

If judge calls still time out:

1. Run with `judge-concurrency=1`.
2. Give your model server at least as many parallel slots as the concurrency.
3. If you configured a fallback chain for the `judge` role, raise
   `judgment.attemptTimeoutMs`. See the notes in
   [`config/roles.example.yml`](config/roles.example.yml).
4. Run with `judge=off`.

`judge.json` in the run directory records every judge call and whether it
failed. The eval harness reports the failure rate per run.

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
| `judge=lean`, `full` or `off` | `lean` | `lean` uses the judge for duplicates only; `full` adds two experimental questions |
| `judge-concurrency=<n>` | `2` | Judge requests sent at the same time |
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
| `candidates.json`, `judge.json` | The merged candidates, and every judge call with its answer or failure |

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

- **Confirmed by the first eval run:** the headless flags
  `-p --mode json --no-session`; the linked agents are found and dispatched;
  the run writes a valid `findings.json` whose cited paths, lines and quotes
  all exist.
- **Not confirmed:**
  - which model each role alias resolved to (`model: "@reviewa, @slow"`): if
    `reviewa` or `reviewb` is unset, the probe silently uses the fallback;
  - the `--max-cost` flag.
  - `omp plugin link` of this repository. The first eval run used the links
    of `install.sh`. The omp source shows that a linked package with an `omp`
    field in `package.json` contributes `skills/` and `agents/`, and keeps
    the agents' `model` selectors. It was read, not run.
- **The Spec Kit extension has not been installed.** The tests check
  `extension/extension.yml` against the rules of Spec Kit's manifest validator,
  but `specify extension add --dev` has not been run. Not checked: that the
  command lands in `.omp/commands/`, that the hook prompt appears after
  `/speckit.tasks`, and that the command can read `skill://speckit-review`.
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
