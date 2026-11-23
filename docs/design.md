# Design

[← Back to README](../README.md)

This document records why omp-speckit-review is built the way it is, what was
decided, and what comes next. [Usage](usage.md) says how to use it.

## The gap

Spec Kit has two checks around the planning artifacts:

- `speckit-analyze` compares `spec.md`, `plan.md`, `tasks.md` and the
  constitution with each other. It never opens the code.
- `speckit-converge` reads the code, but it treats the artifacts as the truth
  and asks only what is still unbuilt.

Neither asks whether the artifacts are right about the system they change.
That is where a careful human reviewer finds problems. The review that
prompted this skill left nine comments on a spec pull request. None could be
found from the three artifacts alone. Each came from holding one statement
against something outside them:

| Kind of problem | What the statement collided with | The check that finds it |
|---|---|---|
| A change to an application-wide setting breaks an existing feature | An existing consumer of that setting | For each cross-cutting change, list every consumer |
| Example payloads use fields the API does not have | The contract and the handler | Check every as-is statement against its authoritative source |
| A requirement extends a structure nothing reads | The path the user interface really uses | Trace the path; ask for the smallest sufficient change |
| A decision is left open | A project rule that could close it now | List every deferred decision and who decides |
| A check compares a thing with itself | The absence of an independent oracle | Ask what each check could fail on |
| A test task needs browsers and a restart | The harness as it exists | Check each test task against the harness |
| Two requirements contradict each other | A real-world input | Run realistic inputs through all rules at once |
| Process residue in the record | The document itself | State each decision once |

The six passes in `references/passes.md` are these checks, ordered from "does
the feature make sense" to single tasks.

## What exists already

No public tool was found that does this for Spec Kit (searched November 2026):

| Tool | What it does | Why it is not enough |
|---|---|---|
| Red Team extension | Adversarial lens agents attack a spec before planning | Spec only; lenses follow themes such as money or regulation, not the codebase |
| Spec Critique extension | Product and engineering lenses between plan and tasks | Does not say it reads code |
| API Evolve extension | Breaking-change detection on contract files | Diffs contracts only; misses prose and application-wide settings |
| Ripple extension | Side effects across nine categories | Runs after implementation |
| Generic plan-review and spec-review skills | Persona or angle-based critique; one checks symbols and paths | They reason about the text, or expect another plan format |

The strongest outside evidence is a write-up of one team's plan reviews
(`eirkkr/fieldkit` issue 97). Checking claims against the code and running
assumptions found the most. Wording review and a pre-mortem found little. This
skill is built on that result: **check, do not reason.**

## Decisions

**Claims first, then checks.** One agent extracts every checkable statement
before anyone judges. Both verifiers then work from the same list, which makes
their results comparable and makes coverage visible: every claim must end as a
finding, a question, held, or not checked.

**Evidence or question.** A finding without a `path:line` that collides with
the artifact is a question. This is the main guard against generic advice. The
eval harness enforces the mechanical half: it checks that every cited path,
line and quote exists.

**Two verifiers on different model families.** Only the verification stage is
doubled. Extraction and the final report each need one author. The second
verifier doubles the most expensive stage; the eval has to show that it finds
things the first one misses, or it should be dropped.

**Cross-examination instead of voting.** A finding only one verifier raised is
sent to the other with the task to disprove it from the repository. A rebuttal
needs a `path:line` as well. This filters confident mistakes better than
counting votes, and it costs little because the question is narrow.

**The judge decides, it never discovers, and by default it decides one
thing.** omp's `judge` role runs typed judgments with probabilities, often on
a small local decision model. Such a model is fast and cheap on short inputs,
weak on long ones, and it cannot read the repository. The design started with
three jobs for it: tag cross-cutting changes, detect duplicate findings, and
check that cited lines support a finding. One measured run, with the judge's
answers set beside the arbiter's decisions, kept one of them. Duplicate
detection worked: both inputs are short and nothing else is needed to answer.
The other two ask about the repository, which the judge does not see: it
called every change cross-cutting, and it called most confirmed findings
unrelated to their evidence. They remain as an experimental mode. The judge
cannot delete a finding in any mode, and uncertain answers go to the arbiter.

**The judge is rationed.** The first run sent every judge question as one
unpaced batch. omp sends up to 32 batch requests at once, a local decision
model serves a few, and two thirds of the calls timed out. The skill now
treats judge capacity as scarce: rules settle what they can before the judge
is asked, states are cut short, batches are paced and chunked, failures lead
to back-off and then to the arbiter, and a run has a budget. The judge was
always optional for correctness, because the arbiter re-checks everything the
judge does not settle. So giving up on the judge early costs arbiter time,
not findings.

**Roles, not models.** The skill and agents name omp roles
(`review_primary`, `review_alt`, `review_verify`, `judge`, with `default` and
`slow` as fallbacks). Models are set in the user's config. Every agent asks
for a review role first, so a review does not depend on the user's everyday
`default` role. That role often runs with auto reasoning, which changes the
effort per call and makes reviews incomparable with each other and with eval
runs. The workhorse agents use `review_primary` and only the arbiter uses
`review_verify`, so the expensive model runs only where it decides the
result. A user who sets nothing still gets a full review on the standard
roles. Review roles start with `review_` and mean the same seat as in
omp-branch-review.
The repository stays free of model IDs and keeps working as models change.

**Thin agents, one playbook.** The agent files hold a name, a role and a few
lines. The instructions live in the skill's reference files, which the agents
read through `skill://`. The two probes must be identical apart from name and
role; a test checks that.

**Files between stages.** Agents write JSON to the run directory and return
the path. This avoids truncated subagent output, leaves a full record for
debugging and calibration, and keeps the format independent of omp's
structured-output settings.

**Read-only, outside the repository.** The run directory is under the temp
directory by default. Nothing is written into the feature directory, so a
review never shows up in a diff.

**User-level, not project-level.** The skill and agents ship as one omp
plugin, installed once per user. The skill learns a project's rules at run
time from `AGENTS.md`, the constitution and the templates. A project does not
need to change to be reviewed.

**The engine is a plugin, the trigger is an extension.** omp loads `skills/`
and `agents/` from a linked plugin, so `omp plugin link` replaces hand-made
symlinks. A plugin cannot set model roles, so roles
stay in the user's config. Spec Kit has its own extension system with hooks
around each command, and an omp integration that turns extension commands
into omp slash commands. The extension in `extension/` is opt-in per project
and holds no instructions. Its one command calls the skill. Its directory is
not called `commands/` at the root, because omp would load that as plugin
commands.

**The hook is `after_tasks`, and it is optional.** After `/speckit.tasks` all
three artifacts exist, so every pass can run. An optional hook shows a prompt
and the user decides. A mandatory hook would start two verifiers after every
task generation, in a session already full of that work. `after_analyze`
would match the old advice to review once analyze is clean, but many teams
skip analyze. `before_implement` comes too late to change the spec cheaply.

**Evals beside the skill.** The cases pin public commits and live in this
repository, not in the reviewed project. The harness uses only the Python
standard library.

## Limits

- "Does this feature make sense" stays a judgment. The intent pass reports
  overlap and unneeded scope when it can cite them, and asks otherwise.
- The semantics pass depends on knowing what real inputs look like. The
  playbook asks for a concrete input table; that makes such findings more
  likely, not certain.
- The harness detects a leaked answer key; it does not sandbox the run.
- A finding can be correct and still unwelcome. Severity and bucket are the
  arbiter's judgment, not a measurement.

## Next

In order:

1. **First run.** Link the plugin, configure roles, run the skill on the
   first case with `probes=1`. Fix what the omp runtime rejects (see
   [Status](status.md)). Then install the extension in a scratch Spec Kit
   project and check that the hook prompt appears after `/speckit.tasks`.
2. **Baseline.** Run `speckit-analyze` alone on the same commit and record
   which expected items it reports.
3. **Measure single against dual.** Three runs each. Decide whether the
   second verifier stays the default.
4. **More cases.** Mine the other spec pull requests that have human review
   comments. Add a control once the first case's pull request is approved.
   Hold at least one case out.
5. **Calibrate the judge** from `judge.json` of real runs.
6. **Tune the playbook from misses**, never from one case's wording.
7. **Seeded defects** for volume, reported apart from real cases.
8. **Choose a license and decide on publication.** Before the repository goes
   public: confirm where it should live, ask the reviewer whose comments the
   first case paraphrases, and check that no private model ID or endpoint is
   in the history. After that, set the license in `package.json` and
   `extension/extension.yml`, and decide on an omp marketplace entry and a
   submission to Spec Kit's community extension catalog. The id `review` is
   taken there; this extension uses `spec-review`.
