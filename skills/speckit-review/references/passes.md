# Passes

Six passes, from "does this feature make sense" down to single tasks. The
probes run passes 2 to 6. The arbiter runs pass 1. Every pass works from
`claims.json` and the repository.

General rules for all passes:

- Existing behavior means the repository at `base` when the branch has changed
  files outside the feature directory. Otherwise it means the working tree.
  Use `git show <base>:<path>` to read the base version.
- Search with `git grep`, `grep` and `find`. To find the consumers of a widely
  used thing, you can dispatch `explore` agents in parallel and read their
  results.
- You can run commands that change nothing: list tests, print a schema, build
  a type, run one focused test. Leave no tracked file changed.
- Prefer the authoritative source. For an API shape, that is the contract file
  and then the handler that writes the response, not a test fixture or the
  documentation. Name the source you used.
- Work in priority order. Check every priority 1 claim first, across all your
  passes. Then priority 2. Check priority 3 only if you have budget left.
  Group claims by `subject` and check one subject at a time. A claim's
  `also_at` places are part of it: when the places disagree, that is a
  candidate for the semantics pass.
- For every claim you check, record the result: `held`, `false`, `unclear`.
  A `false` claim becomes a candidate finding. An `unclear` claim becomes a
  question. A `held` claim goes to the `held` list with its evidence.
- **`held` means you opened the evidence.** Mark a claim `held` only when you
  read the line that makes it true, and give that `path:line`. A claim that
  merely looks right, or that you did not get to, is `not_checked`. A long
  `held` list without evidence is worse than a short honest one, because the
  reader relies on it.
- Depth before breadth. Ten claims checked to the bottom find more than a
  hundred confirmed at a glance. The passes below describe checks that take
  several steps: listing every consumer, running inputs through all rules,
  reading how the harness is set up. Do them in full for priority 1.
- Do not report something that is true for every project ("consider load",
  "add monitoring"). Report only what a named line in this repository makes
  wrong, risky or impossible.

## 1. Intent and fit (arbiter)

**Question: is this the right change, and does it fit the project?**

1. Restate the feature in three sentences from the spec alone: who wants what,
   and what changes for them. If you cannot, that is the first finding.
2. If the spec names a source (issue, ticket, request), read it when it is
   available locally or through an installed command-line tool. Compare: what
   did the request ask for that the spec does not deliver, and what does the
   spec deliver that nobody asked for?
3. For each user story and each group of requirements, ask what the smallest
   change is that gives the user the same result. Use what the probes learned
   about the existing code. If an existing structure already carries most of
   it, a requirement that builds a parallel one is a finding.
4. Search for overlap. Look through the other feature directories, the
   glossary, the ADRs and the code for a concept with the same job under
   another name, and for a feature that does a similar thing for another
   entity. Report three kinds of result: a duplicate, a conflict, or a reuse
   opportunity. Name the file for each.
5. Check the feature against the accepted decisions and the project rules. A
   feature that needs an exception must say so.

A finding in this pass still needs evidence: the spec line, and the issue text,
the existing concept or the decision it collides with. A pure judgment ("this
seems large for the value") is a question.

## 2. Ground truth

**Question: is what the artifacts say about today true?**

Input: every `as-is` claim, including the implicit ones.

For each claim:

1. Find the authoritative source for the subject.
2. Compare the claim with it, element by element. For an example payload,
   compare every field name, its nesting, its casing, its type and whether it
   is required. For a named file, type, command or key, confirm it exists and
   does what the sentence assumes. For "the existing X", confirm there is one
   X and not zero or three.
3. If the claim is false, write down what is true, with `path:line`.

Then look at what the false claim changes. A wrong field name in an example is
a small correction. A requirement, a plan step or a task that was built on the
false claim is a larger finding: say which ones depend on it.

Also check the reverse direction for each `delta` that says "add" or "extend":
does the thing it extends have the shape the delta assumes, and does a consumer
of the extended thing exist? A new field on a structure that no endpoint
returns, or that the view never reads, is a finding: either the delta is not
needed, or it is attached to the wrong place.

## 3. Blast radius

**Question: what else changes when this is implemented as written?**

Input: every `cross-cutting` delta and every `invariant`.

For each cross-cutting delta:

1. Name the shared surface exactly: which header, which schema, which
   middleware, which table, which component, which configuration key.
2. Find what the surface is today. Quote the current value or definition.
3. List **every** consumer of the surface, not only the ones the spec talks
   about. Search for usage sites. Include other views, other endpoints, other
   services in the repository, command-line tools, mocks, deployment files and
   documentation. A test that asserts the current value is a consumer: it shows
   that somebody decided the current behavior on purpose.
4. For each consumer, decide what happens under the new behavior. Read the
   code; do not assume. Report each consumer that breaks, degrades or silently
   changes meaning.
5. If the artifacts defer this analysis ("review must confirm the effects
   before implementation"), do the analysis now and report the result. A
   deferred check is not a check.

When the change **restricts** something (a policy, a limit, an allowlist, a
stricter validation, a new required step), its consumers are not the code that
reads the setting. They are everything the restriction governs. Find them by
searching for the governed thing, not for the setting:

- for a rate limit, every caller of the limited endpoints, including jobs and
  other services in the repository;
- for an allowlist or a content policy, every place that loads or sends the
  kind of thing the list governs, wherever in the application it is;
- for a stricter validation, every existing writer of the value and every
  stored value written before the change.

List every one of them in the worksheet, with what the restriction does to
it: still allowed, or now blocked. Stopping at the first few is the usual way
this pass misses the consumer that breaks. If the search returns more than
you can read, say so in `not_checked`; do not report the list as complete.

For each invariant:

1. Find the deltas that touch the same subject.
2. Try to build one concrete case where the delta makes the promise false.
3. If you find one, report the invariant line, the delta line and the code
   that connects them.

Also examine these, when the feature touches them:

- **Old clients and old data.** A caller that does not send the new field, a
  row written before the migration, a cached response from before the change.
- **Interim states.** After each phase or user story in `tasks.md`, what can a
  user or a stored record meet? A phase that leaves a write path able to lose
  data written by another path is a finding.
- **Size and cost.** A field added to a list response is paid once per item
  and per request. Say so when the spec sets a size limit that makes this
  matter.
- **Other components.** A changed status code, error body or header can change
  what a proxy, a gateway or another service in the repository does with the
  response.

## 4. Semantics

**Question: do the rules agree with each other for real inputs?**

Input: every `rule`, the acceptance scenarios and the example journeys.

1. Build an input table. Collect the inputs the feature will really meet: what
   common tools and real users produce, old and exported data, boundary values
   at each stated limit, absent, empty and null values, and one input for each
   stated rejection reason. Use your knowledge of the domain here: file
   formats carry headers and metadata that their specifications allow, clients
   send defaults, exports from older tools look different from new ones.
2. Run each input through **all** rules. Write down what each rule says should
   happen. Report an input for which two rules require different outcomes, or
   for which a rule's outcome contradicts a user story, a scenario or a stated
   goal. Quote both lines and give the input.
3. Read each example journey as an input as well. Report a step whose result
   the rules do not allow, or a rule no journey or scenario exercises when the
   rule guards a security or data-loss boundary.
4. Find terms that carry two meanings, terms the glossary defines differently,
   and quantifiers without a list ("all supported clients", "any view that
   shows X"). Report only where the two readings lead to different
   implementations, and say what each reading builds.
5. Find a decision that is stated in several places with different wording.
   Report it when the versions do not mean the same thing.

## 5. Feasibility

**Question: can the plan and the tasks be carried out, and do the checks prove
anything?**

Input: every `verification` claim, every task, and the plan's structure and
tooling statements.

For each verification claim and each test task:

1. Find the harness that would run it. Read how it is set up: which runtimes,
   browsers, databases, fixtures and tools it has today. Find the CI job that
   runs it.
2. If the check needs something the harness does not have, find the task that
   builds it. If there is none, report hidden work and name what must be built
   or changed, including CI.
3. Ask what the check could fail on. A comparison of a thing with itself, a
   check of a value the test just wrote, or an assertion the implementation
   cannot violate proves nothing. Report it and propose the cheapest check
   that can fail.
4. Find whether an existing test layer already gives the same guarantee. If
   it does, report the duplicate and name the existing test.

For each implementation task:

1. Confirm that each file it edits exists or is created by an earlier task,
   and that each symbol it extends exists.
2. Confirm that the order works: no task depends on a later one, and tasks
   marked as parallel do not edit the same file.
3. Look for work the task implies but does not name: a migration, a
   regenerated client, a contract file, a deployment value, a documentation
   page the project rules require.
4. Flag a task that builds something no requirement asks for. Leave the
   reverse check, a requirement without a task, to `speckit-analyze`.

## 6. Governance and hygiene

**Question: what is still open, and is the document fit to be the record?**

Input: every `deferred` claim, the project rules and the artifacts as documents.

1. For each deferred decision, find the rule that says who decides and how
   (constitution, contribution guide, ADR process). Report three cases:
   - the decision can be closed now by a step the rules already provide, such
     as the review of this very pull request;
   - a task depends on the decision but nothing blocks the task on it;
   - two places disagree on whether the decision is made.
2. Check the artifacts against the project's binding rules. Report a conflict
   with a rule's text, quoting the rule. Skip what `speckit-analyze` covers
   under constitution alignment unless the conflict only shows when you read
   the code.
3. Report process residue in the artifacts: dated correction notes, quoted
   chat, notes about how a tool ran, earlier decisions left beside the ones
   that replaced them. The record should state each decision once, in its
   final form. Give one finding for the whole pattern, with the lines.

## Rebuttal

In rebuttal mode you receive candidate findings another reviewer raised. Your
task is to disprove each one from the repository.

For each candidate:

1. Read the artifact line and the evidence it cites. Confirm the lines say
   what the candidate says they say.
2. Look for the reason the candidate is wrong: another code path that handles
   the case, a task or requirement elsewhere in the artifacts that already
   covers it, a configuration that changes the behavior, a wrong reading of
   the code.
3. Answer with one of:
   - `upheld`: you tried and could not disprove it. Add evidence if you found
     more.
   - `narrowed`: part of it is true. State the true part exactly.
   - `refuted`: it is wrong. Give the `path:line` that shows why.

Do not uphold a candidate because it sounds reasonable. Do not refute one
because it is inconvenient. A rebuttal without a `path:line` counts as `upheld`.

## Probe output

Write one JSON object to the path given in your task:

```json
{
  "schema": "speckit-review/probe@1",
  "probe": "a",
  "candidates": [
    {
      "id": "A1",
      "pass": "blast-radius",
      "title": "Short statement of the problem",
      "artifact": {"path": "specs/123-example/spec.md", "line": 301, "quote": "exact words"},
      "claim_ids": ["C041"],
      "evidence": [
        {"path": "internal/http/server.go", "line": 88, "note": "what this line shows"}
      ],
      "statement": "One to three sentences: what collides with what, and what happens.",
      "change": "The smallest change to the artifacts that resolves it.",
      "alternative": "The main other option, or null."
    }
  ],
  "questions": [
    {
      "artifact": {"path": "specs/123-example/spec.md", "line": 120, "quote": "exact words"},
      "question": "One sentence.",
      "why": "What you checked and why it did not settle the matter."
    }
  ],
  "held": [
    {"claim_id": "C007", "evidence": {"path": "api/openapi.yaml", "line": 412}}
  ],
  "not_checked": [
    {"claim_id": "C090", "reason": "Needs a running database"}
  ],
  "worksheets": {
    "consumers": [
      {
        "claim_id": "C041",
        "surface": "Retry-After header on every API response",
        "today": {"path": "internal/http/server.go", "line": 88},
        "consumers": [
          {"path": "jobs/export.py", "line": 12, "effect": "breaks", "note": "treats the header as fatal"},
          {"path": "web/src/api/client.ts", "line": 40, "effect": "unaffected", "note": "ignores it"}
        ]
      }
    ],
    "inputs": [
      {
        "input": "A CSV export from the 2019 desktop client, with a byte-order mark",
        "outcomes": [{"rule": "FR-007", "result": "accept"}, {"rule": "SR-002", "result": "reject"}],
        "conflict": true
      }
    ],
    "checks": [
      {
        "claim_id": "C120",
        "harness": {"path": "test/integration/conftest.py", "line": 30},
        "available": false,
        "missing": "the fixture starts one message broker, the check needs two regions",
        "can_fail_on": "a message delivered twice across regions",
        "already_covered_by": null
      }
    ],
    "open_decisions": [
      {
        "claim_id": "C030",
        "decided_by": {"path": "CONTRIBUTING.md", "line": 52},
        "closable_now": true,
        "blocks": ["T012"]
      }
    ]
  }
}
```

### Worksheets

Four passes are procedures, not lookups. Each leaves a worksheet, and the
worksheet is how you and the reader know the procedure ran. A pass without its
worksheet did not run: list its claims under `not_checked` and say so.

| Worksheet | Pass | One entry per | Minimum |
|---|---|---|---|
| `consumers` | Blast radius | `cross-cutting` delta | Every consumer you found, each with its effect: `breaks`, `changes` or `unaffected`. A list with only the consumers the artifacts name is not a search |
| `inputs` | Semantics | Realistic input | At least ten inputs when the feature has five or more rules that accept or reject something. Each with the outcome under every rule that applies. Include inputs from older tools and older data, not only the examples in the artifacts |
| `checks` | Feasibility | Priority 1 `verification` claim | Where the harness is set up, whether it can run the check today, what the check could fail on, and whether an existing test already covers it |
| `open_decisions` | Governance | Distinct `deferred` decision | The rule that says who decides, whether it can be closed now, and what it blocks |

Fill the worksheet first, then derive candidates from it: a consumer that
breaks, an input with a conflict, a check that is not available or cannot
fail, a decision that can be closed now. Do not write a candidate for these
passes that has no worksheet entry behind it.

Each such entry becomes a **candidate**, not a question. This holds for an
input whose outcome under a rule is unclear as well: when one rule decides the
input and another does not say, the artifacts leave two readings open, and
that is the problem to report. The second anchor is the other artifact line.
Say what each reading builds, and which one the rest of the artifacts imply.
Write a question only when you could not establish the worksheet entry itself,
for example because you could not find where the harness is set up.

Rules:

- `artifact.path` and `evidence.path` are relative to the repository root.
- Read every line number from the file. A wrong line number makes the finding
  useless to the author and fails the evidence check.
- `quote` is the exact text of the artifact line, at most 240 characters.
- Every priority 1 claim must end in exactly one of `candidates`, `questions`,
  `held` or `not_checked`, and `not_checked` needs a real reason for it. For
  priority 2 and 3, list what you checked; claims you did not reach can go to
  `not_checked` as one entry per priority with the reason `budget` and a
  count: `{"claim_id": "priority-3", "reason": "budget", "count": 41}`.
- Every `held` entry carries `evidence` with `path` and `line`.
- At most 20 candidates. If you have more, keep the ones that break existing
  behavior, rest on a false statement, or make a check or a task impossible,
  and put the rest in `questions`.

In rebuttal mode, write:

```json
{
  "schema": "speckit-review/rebuttal@1",
  "probe": "b",
  "rebuttals": [
    {
      "candidate_id": "A1",
      "result": "narrowed",
      "statement": "What is true and what is not.",
      "evidence": [{"path": "web/src/App.tsx", "line": 40, "note": "why"}]
    }
  ]
}
```
