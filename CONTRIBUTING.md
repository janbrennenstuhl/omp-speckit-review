# Contributing to speckit-review

Thank you for helping. Bug reports, false-positive reports, eval cases, documentation fixes, and prompt improvements are all welcome.

By taking part you agree to the [Code of Conduct](CODE_OF_CONDUCT.md). Security problems go through [SECURITY.md](SECURITY.md), not through public issues.

## What is in this repository

[AGENTS.md](AGENTS.md) has the layout and the rules, for people and coding agents alike. The most important rules:

- Never tune the skill to an eval case.
- Roles, not models: no model ID in the skill, the agents or committed config.
- The two verifier agents stay identical apart from name, description and model.
- State what was not verified. When you confirm or disprove an item, update [docs/status.md](docs/status.md).

[docs/design.md](docs/design.md) records why the review is built the way it is, and what comes next.

## Set up

```sh
git clone https://github.com/janbrennenstuhl/omp-speckit-review.git
cd omp-speckit-review
omp plugin link .
```

The link is a symlink, so your edits apply to the next `omp` session without a reinstall.

## Report a problem

Open an issue with the matching template. The most useful reports contain:

- the `omp` version (`omp --version`), the Spec Kit version, and the speckit-review commit,
- the command you ran, with its arguments,
- the models behind your review roles (see [docs/models.md](docs/models.md)),
- the relevant part of `report.md`, and of `findings.json` from the run directory.

**Remove private code and secrets before you post.** A report quotes the artifacts and the code under review.

A false positive (a finding that is wrong) and a false negative (a real problem that the review missed) are both bugs. For either one, a small public reproduction is worth more than a description.

## Change the skill, a reference, or an agent

The evidence for a change is an eval run. [omp-review-evals](https://github.com/janbrennenstuhl/omp-review-evals) holds the harness that runs the skill blind on pinned commits where a human reviewed a spec, and compares the findings. It needs Python 3.9+ and nothing else.

```sh
# in a checkout of omp-review-evals
python3 eval.py run aib-510-service-icons --runs 3
python3 eval.py summary
```

Put the result before and after your change in the pull request. See its [README](https://github.com/janbrennenstuhl/omp-review-evals#readme) for cases, measures and calibration.

## Checks

Run before every commit:

```sh
# in a checkout of omp-review-evals beside this one; its tests read this skill's text
python3 -m unittest discover -s tests
python3 eval.py validate
```

## Change the documentation

Write short, plain sentences. Update the README and the guide under `docs/` together when an argument, a role, or a default changes. Check that relative links and anchors still resolve.

## Commits and pull requests

- Use [Conventional Commits](https://www.conventionalcommits.org/): `fix: ...`, `feat: ...`, `docs: ...`, `chore: ...`.
- Sign off every commit with `git commit -s`. The sign-off certifies the [Developer Certificate of Origin](https://developercertificate.org/).
- Keep one topic per pull request.
- Add a line to the `Unreleased` section of [CHANGELOG.md](CHANGELOG.md) for every change a user can notice.
- Do not change version numbers. The maintainer sets them at release, in `package.json`, `extension/extension.yml`, and the README badge.

## License

Your contribution is licensed under the [MIT License](LICENSE.md) of this project.
