# Spec Kit

[← Back to README](../README.md)

speckit-review is the review gate between planning and building in a
[Spec Kit](https://github.com/github/spec-kit) project. It runs after
`/speckit.tasks` and before you open the spec pull request.

## Where it fits

```text
specify → plan → tasks → speckit-review → implement → converge → branch-review → PR
```

[branch-review](https://github.com/janbrennenstuhl/omp-branch-review) is the sibling
gate at the other end: it reviews the code that was built, before you merge.

## speckit-review and the Spec Kit checks

| | `speckit-analyze` | `speckit-converge` | speckit-review |
|---|---|---|---|
| **Question** | Do spec, plan and tasks agree with each other? | What is still unbuilt? | Are spec, plan and tasks right about the code they will change? |
| **Reads the code** | No | Yes, with the artifacts as the truth | Yes, with the code as the truth |
| **When** | After `/speckit.tasks` | After `/speckit.implement` | After `/speckit.tasks` |

The review does not repeat `speckit-analyze`. Run the two in either order.
Why the gap exists: [Design](design.md#the-gap).

## The extension

The Spec Kit extension adds two commands and an optional `after_tasks` hook:

- `/speckit.spec-review.run` starts the read-only review.
- `/speckit.spec-review.remediate` triages `findings.json` and updates the
  feature's artifacts.

When `/speckit.tasks` finishes, Spec Kit offers `/speckit.spec-review.run` and
you decide. It never runs unasked, because a review takes time and money.

Decline the hook if you want a clean context, and run
`/speckit.spec-review.run` later in a fresh session. After applying fixes with
`/speckit.spec-review.remediate`, run `/speckit.analyze` to verify cross-artifact
consistency and re-run the affected review passes.

Install and remove it: [Installation](installation.md#3-the-spec-kit-extension-optional).
