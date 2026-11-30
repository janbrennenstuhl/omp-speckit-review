# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- The report ends with **Next steps**: ordered prompts to decide, apply the edits, run `/speckit.clarify`, regenerate tasks and re-check, to run in a new session. `findings.json` holds them as `next_steps`.

## [0.1.0] - 2026-11-26

First public release. Experimental: see [docs/status.md](docs/status.md) for what is confirmed and what is not.

### Added

- `speckit-review` skill: reviews a Spec Kit feature (`spec.md`, `plan.md`, `tasks.md`) against the repository it will change, before implementation, and writes `report.md` and `findings.json`.
- Four omp agents: `spec-claims` extracts claims, `spec-probe-a` and `spec-probe-b` check them against the code blind to each other and then cross-examine, and `spec-arbiter` rates and writes the report.
- Six passes: intent, ground truth, blast radius, semantics, feasibility, and governance. A finding needs the artifact line and a `path:line` in the code that collides with it. Without the second, it is a question.
- Model roles: every agent asks for a review role first (`review_primary`, `review_alt`, `review_verify`) and falls back to a standard `omp` role, so a review does not depend on your everyday `default` role or its effort. An optional `judge` finds duplicates. The roles have the same names and meaning as in omp-branch-review, so one config serves both.
- Model guidance in `docs/models.md`: a recommended config and the variations High stakes, Fastest, Open weights, One provider only and Local judge.
- Spec Kit extension with the `/speckit.spec-review.run` command and an optional `after_tasks` hook.
- `schema/findings.schema.json`, the format of `findings.json`.
- User documentation under `docs/`, with the time and cost of two real runs in `docs/usage.md`.

[Unreleased]: https://github.com/janbrennenstuhl/omp-speckit-review/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/janbrennenstuhl/omp-speckit-review/releases/tag/v0.1.0
