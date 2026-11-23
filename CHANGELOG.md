# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

First version, 0.1.0. Not released yet.

### Added

- `speckit-review` skill: reviews a Spec Kit feature (`spec.md`, `plan.md`, `tasks.md`) against the repository it will change, before implementation, and writes `report.md` and `findings.json`.
- Four omp agents: `spec-claims` extracts claims, `spec-probe-a` and `spec-probe-b` check them against the code blind to each other and then cross-examine, and `spec-arbiter` rates and writes the report.
- Role-based model selection with fallbacks, and an optional `judge` for duplicate detection. Claim extraction and the first verifier use the standard `default` role, the workhorse. Only the arbiter uses `slow`, the exception. Custom roles are `review_alt` (second verifier) and the optional `review_verify` (arbiter), with the same names and meaning as in omp-branch-review. Model guidance has one source, `docs/models.md`: GPT‑6.2 Sol `:medium` for `default`, Claude Opus 5.5 `:high` for `slow`, Claude Sonnet 5.5 `:high` for `review_alt` and TypeSafe Jev 1.14 for `judge`, with High stakes, Fastest, Budget, One provider only and Local judge variations. Every config on the page sets every role, including `review_verify`, so no seat depends on a fallback. The guide compares winnow:e4b, TypeSafe Jev 1.14, Gemini Decision 1 and GPT‑6 Luna Decisions for the `judge`.
- Spec Kit extension with the `/speckit.spec-review.run` command and an optional `after_tasks` hook.
- Eval harness, now in [omp-review-evals](https://github.com/janbrennenstuhl/omp-review-evals). It moved there with its history, because it serves both review skills.
- User documentation under `docs/`, MIT license, and the standard repository files.
- Checks carried over from an architecture review: facts stored a second time, statements the feature makes false, consumers followed to their final outcome, the value a check reads against the value used, inputs that almost match, absolutes, examples that restrict nothing, missing journey tests and telemetry tasks, and second mechanisms. Rules and decision records that the branch changes count as proposals. Not measured yet.
- `spec-claims` selects `"@default, @slow"` instead of a lone `"@default"`, so it gets the effort set on the `default` role. omp gives an agent with only `@default` the lead's model without that effort ([#9](https://github.com/janbrennenstuhl/omp-speckit-review/issues/9)).
- The repository lives in the `janbrennenstuhl` organization. Links, the clone URL and the extension metadata point to `janbrennenstuhl/omp-speckit-review`. GitHub redirects the old `jbspeakr/omp-speckit-review` URLs.

[Unreleased]: https://github.com/janbrennenstuhl/omp-speckit-review/commits/main
