# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

First version, 0.1.0. Not released yet.

### Added

- `speckit-review` skill: reviews a Spec Kit feature (`spec.md`, `plan.md`, `tasks.md`) against the repository it will change, before implementation, and writes `report.md` and `findings.json`.
- Four omp agents: `spec-claims` extracts claims, `spec-probe-a` and `spec-probe-b` check them against the code blind to each other and then cross-examine, and `spec-arbiter` rates and writes the report.
- Role-based model selection with fallbacks, and an optional `judge` for duplicate detection. Every agent asks for a review role first, so a review does not depend on your everyday `default` role or its effort: auto reasoning lets the effort change on every call, and reviews could then not be compared with each other or with eval runs. Claim extraction and the first verifier use `review_primary`, the workhorse, then `default`. Only the arbiter uses the strongest model, through `review_verify`, then `slow`. `review_alt` serves the second verifier. The roles have the same names and meaning as in omp-branch-review. Model guidance has one source, `docs/models.md`: GPT‑6.2 Sol `:medium` for `review_primary`, Claude Opus 5.5 `:high` for `review_verify`, Claude Sonnet 5.5 `:medium` for `review_alt` and TypeSafe Jev 1.14 for `judge`, with High stakes, Fastest, Open weights, One provider only and Local judge variations. Open weights puts every seat on a downloadable model through OpenRouter: DeepSeek V4.1 Flash 1017 for `review_primary`, Kimi K3.1 Pro for `review_verify` and GLM-5.3 for `review_alt`, and the local winnow:e4b as `judge`. Every config on the page sets every review role with a fixed effort and leaves `default` and `slow` alone, so no seat depends on a fallback. The guide compares winnow:e4b, TypeSafe Jev 1.14, Gemini Decision 1 and GPT‑6 Luna Decisions for the `judge`.
- Spec Kit extension with the `/speckit.spec-review.run` command and an optional `after_tasks` hook.
- Eval harness, now in [omp-review-evals](https://github.com/janbrennenstuhl/omp-review-evals). It moved there with its history, because it serves both review skills.
- User documentation under `docs/`, MIT license, and the standard repository files.
- Checks carried over from an architecture review: facts stored a second time, statements the feature makes false, consumers followed to their final outcome, the value a check reads against the value used, inputs that almost match, absolutes, examples that restrict nothing, missing journey tests and telemetry tasks, and second mechanisms. Rules and decision records that the branch changes count as proposals. Not measured yet.
- `spec-claims` and `spec-probe-a` select `"@review_primary, @default"`, never a lone `"@default"`. omp gives an agent with only `@default` the lead's model without the effort set on the role ([#9](https://github.com/janbrennenstuhl/omp-speckit-review/issues/9)).
- The repository lives in the `janbrennenstuhl` organization. Links, the clone URL and the extension metadata point to `janbrennenstuhl/omp-speckit-review`. GitHub redirects the old `jbspeakr/omp-speckit-review` URLs.

[Unreleased]: https://github.com/janbrennenstuhl/omp-speckit-review/commits/main
