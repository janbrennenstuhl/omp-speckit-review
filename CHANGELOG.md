# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

First version, 0.1.0. Not released yet.

### Added

- `speckit-review` skill: reviews a Spec Kit feature (`spec.md`, `plan.md`, `tasks.md`) against the repository it will change, before implementation, and writes `report.md` and `findings.json`.
- Four omp agents: `spec-claims` extracts claims, `spec-probe-a` and `spec-probe-b` check them against the code blind to each other and then cross-examine, and `spec-arbiter` rates and writes the report.
- Role-based model selection with fallbacks, and an optional `judge` for duplicate detection.
- Spec Kit extension with the `/speckit.spec-review.run` command and an optional `after_tasks` hook.
- `install.sh` as a fallback to the omp plugin system.
- Eval harness under `evals/`.
- User documentation under `docs/`, MIT license, and the standard repository files.

[Unreleased]: https://github.com/jbspeakr/omp-speckit-review/commits/main
