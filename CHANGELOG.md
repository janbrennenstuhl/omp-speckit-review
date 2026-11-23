# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

First version, 0.1.0. Not released yet.

### Added

- `speckit-review` skill: reviews a Spec Kit feature (`spec.md`, `plan.md`, `tasks.md`) against the repository it will change, before implementation, and writes `report.md` and `findings.json`.
- Four omp agents: `spec-claims` extracts claims, `spec-probe-a` and `spec-probe-b` check them against the code blind to each other and then cross-examine, and `spec-arbiter` rates and writes the report.
- Role-based model selection with fallbacks, and an optional `judge` for duplicate detection. The first verifier and the arbiter use the standard `slow` role. Custom roles are `review_alt` (second verifier) and the optional `review_verify` (arbiter), with the same names and meaning as in omp-branch-review. Recommended models are reasoned from the OpenRouter catalog and public benchmarks: GPT‑6.2 Sol as first verifier, Claude Opus 5.5 as second verifier and arbiter, with Best results, Fastest and Budget setups. The guide compares winnow:e4b, TypeSafe Jev 1.14, Gemini Decision 1 and GPT‑6 Luna Decisions for the `judge`.
- Spec Kit extension with the `/speckit.spec-review.run` command and an optional `after_tasks` hook.
- `install.sh` as a fallback to the omp plugin system.
- Eval harness under `evals/`.
- User documentation under `docs/`, MIT license, and the standard repository files.
- Checks carried over from an architecture review: facts stored a second time, statements the feature makes false, consumers followed to their final outcome, the value a check reads against the value used, inputs that almost match, absolutes, examples that restrict nothing, missing journey tests and telemetry tasks, and second mechanisms. Rules and decision records that the branch changes count as proposals. Not measured yet.
- `spec-claims` selects `"@default, @slow"` instead of a lone `"@default"`, so it gets the effort set on the `default` role. omp gives an agent with only `@default` the lead's model without that effort ([#9](https://github.com/janbrennenstuhl/omp-speckit-review/issues/9)).
- The repository lives in the `janbrennenstuhl` organization. Links, the clone URL and the extension metadata point to `janbrennenstuhl/omp-speckit-review`. GitHub redirects the old `jbspeakr/omp-speckit-review` URLs.

[Unreleased]: https://github.com/janbrennenstuhl/omp-speckit-review/commits/main
