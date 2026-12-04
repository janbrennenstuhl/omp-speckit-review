# Claims

A claim is one statement in `spec.md`, `plan.md` or `tasks.md` that can be true
or false, or that commits the team to something. The review checks claims, not
documents. Extract them before anyone judges them, so that every verifier works
from the same list.

## Claim types

| Type | The statement says | Signal words | Checked by |
|---|---|---|---|
| `as-is` | What exists today: behavior, a contract shape, a file, a fallback, a test capability | existing, current, already, today, unchanged, retains, as before | Reading the code or the contract |
| `delta` | What this feature adds or changes | add, extend, new, replace, introduce, proposed, MUST carry | Finding who else depends on the changed thing |
| `invariant` | What this feature promises not to change | remain, preserve, do not alter, no new, unaffected, backward compatible | Looking for a delta that breaks the promise |
| `rule` | A normative requirement on inputs, outputs or states | MUST, MUST NOT, reject, allow, only, never, at most | Running concrete inputs through all rules |
| `verification` | How something will be proven | test, verify, compare, observe, screenshot, in each browser, after restart | Reading the test harness and the CI setup |
| `deferred` | A decision that is not made yet | requires confirmation, before implementation, TBD, needs review, proposed | Reading the project rules for who decides and when |
| `scope` | Why the feature exists, or what is in or out of scope | so that, out of scope, not required, non-goal | The intent pass |

One sentence can hold several claims. Split it. "Extend the existing sessions
response with a new field and keep its cache lifetime" is one `as-is` claim
(a sessions response exists and has a cache lifetime), one `delta` and one
`invariant`.

## Implicit claims

Extract these as well. They are where most false statements hide.

- **Example payloads.** A request or response example for an endpoint that
  exists today claims that every field it shows, except the new ones, exists
  with that name, nesting and type. Record one `as-is` claim per example with
  the endpoint as subject.
- **Named things.** A file path, type name, function, table, configuration key,
  command, test suite or component named as existing is an `as-is` claim that
  it exists and does what the sentence assumes.
- **"The existing X."** Each use claims that X exists and that there is exactly
  one of it.
- **Lists that sound complete.** "All views that show a service" claims the
  list that follows is complete. So does a list of the cases, effects or
  callers a change affects.
- **Absolutes.** "Only", "never", "always", "every" and "no other" claim that
  no counterexample exists. Record the statement as a `rule` or an
  `invariant` and keep the absolute word in the quote.
- **Examples that promise a protection.** An example policy, rule expression
  or configuration snippet that the text presents as restricting something
  claims that it can reject an input. Record one `verification` claim per
  example.
- **Task preconditions.** A task that edits or extends a file claims the file
  exists, or that an earlier task creates it.
- **Test capabilities.** A task or scenario that needs a tool, an environment,
  a browser, a fixture or a restart claims the harness can do that today, unless
  another task builds it.

## Scope of a delta

Tag every `delta` as `local` or `cross-cutting`.

A delta is `cross-cutting` when it changes something that code outside this
feature also depends on. When unsure, tag it `cross-cutting`. Typical surfaces:

- response headers and security policies set for a whole application or server;
- middleware, interceptors, authentication and session handling;
- a schema, type or component that several endpoints or views share;
- the error format, pagination, caching or content negotiation of an API;
- global configuration, feature flags, environment variables, build settings;
- a database table, index or migration that other features read or write;
- logging, tracing and metrics conventions;
- the test harness, fixtures, CI workflows and container images;
- a dependency version.

## Record format

Write `claims.json` as one JSON object:

```json
{
  "schema": "speckit-review/claims@1",
  "feature_dir": "specs/123-example",
  "artifacts": ["spec.md", "plan.md", "tasks.md"],
  "claims": [
    {
      "id": "C001",
      "artifact": "spec.md",
      "line": 212,
      "end_line": 224,
      "quote": "GET /api/orders returns {\"items\": [...], \"next\": ...}",
      "type": "as-is",
      "scope": null,
      "subject": "GET /api/orders response shape",
      "refs": ["FR-004", "US1.2"],
      "priority": 1,
      "also_at": [{"artifact": "tasks.md", "line": 88}],
      "note": "Example payload; new field `eta` excluded"
    }
  ]
}
```

Field rules:

- `id`: `C` plus a three-digit number, in document order, spec first.
- `artifact`: path relative to the feature directory.
- `line`, `end_line`: 1-based line numbers in that file. Read them from the
  file; never estimate.
- `quote`: the exact words from the artifact, at most 240 characters. Shorten
  with `...` in the middle, never reword.
- `type`: one of the seven types above.
- `scope`: `local` or `cross-cutting` for a `delta`, otherwise `null`.
- `subject`: the thing the claim is about, in at most ten words. Two claims
  about the same thing must use the same subject text, because verifiers group
  by it.
- `refs`: requirement, story, scenario and task identifiers the statement
  carries or sits under.
- `priority`: `1`, `2` or `3`. See "Priority".
- `also_at`: the other places that state the same thing. See "One statement,
  one claim".
- `note`: optional, one line, only when the quote alone is not enough to check
  the claim.

## One statement, one claim

Spec Kit artifacts say the same thing many times: once as a requirement, again
in a scenario, in an edge case, in a journey, in the plan and in a task. That
is one claim, not six. A verifier can check a few hundred claims with care and
not a thousand. Every duplicate takes attention from a statement that nobody
has checked.

- Record a statement once, at the place that states it most completely.
  Prefer the requirement over the scenario, and the spec over the plan and the
  tasks.
- Put every other place into `also_at`, with artifact and line. Do not make a
  second claim for it.
- Make a second claim only when the other place says something different:
  another value, another condition, another scope. A different wording that
  changes the meaning is input for the semantics pass, so keep both.
- Extract at the level of one thing that can be checked. A sentence that lists
  five visual features as allowed is one `rule`, not five.

## Priority

Verifiers work through the claims in priority order and may run out of budget.
Set the priority by what a false claim would cost and by how surely it can be
checked.

| Priority | Claims |
|---|---|
| `1` | An `as-is` claim that names something in the repository or shows a payload of an existing endpoint. A `cross-cutting` delta. A `verification` claim that needs a tool, an environment, a browser, a fixture or a restart. An `invariant` about existing behavior. A `rule` at a security or data-loss boundary, including an absolute and an example that promises a protection there |
| `2` | Every other `rule`, `delta`, `invariant`, `verification` and `deferred` claim |
| `3` | `scope` claims, and `as-is` claims about the document or the process |

## Extraction rules

1. Read every artifact from the first line to the last. Do not sample.
2. Extract the `as-is`, `invariant`, `verification` and `deferred` claims, one
   per distinct statement. Extract every `delta` at the level of one changed
   thing, not one sentence. Extract every `rule` that carries a requirement
   identifier.
3. From the supporting files (`research.md`, `data-model.md`, `contracts/`,
   `quickstart.md`, checklists, decision record drafts), extract only what the
   three main artifacts do not already say. Add their lines to `also_at` otherwise.
4. Do not judge. Do not read the code. A claim that looks obviously true is
   still a claim.
5. Do not extract pure headings, template boilerplate, checklist bookkeeping,
   or statements about how the document itself is organized.
6. Expect 80 to 200 claims for a feature with spec, plan and tasks, and never
   more than 300. If you pass 300, you are splitting sentences or recording
   repetitions: merge by subject and move the repetitions into `also_at`
   before you write the file. If you have fewer than 40, you sampled: go back.
7. Before you write the file, count the claims per priority. Priority 1 should
   be the smaller part, usually 30 to 80 claims. If most claims are priority 1,
   the priority tells the verifiers nothing: apply the table again.
