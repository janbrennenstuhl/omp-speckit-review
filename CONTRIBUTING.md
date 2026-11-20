# Contributing

Read [`AGENTS.md`](AGENTS.md) first. It holds the layout and the rules, for
people and coding agents alike. The most important ones:

- Never tune the skill to an eval case.
- Roles, not models: no model ID in the skill, the agents or committed config.
- The two verifier agents stay identical apart from name, description and
  model.
- State what was not verified. When you confirm or disprove an item, update
  [docs/status.md](docs/status.md).

## Checks

Run before every commit:

```sh
python3 -m unittest discover -s evals/tests
python3 evals/eval.py validate
bash -n install.sh
```

## Evals

`evals/` holds a harness that runs the skill blind on pinned commits where a
human reviewed a spec, and compares the findings. It needs Python 3.9+ and
nothing else.

```sh
python3 evals/eval.py run aib-510-service-icons --runs 3
python3 evals/eval.py summary
```

See [evals/README.md](evals/README.md) for cases, measures and calibration.

## Design

[docs/design.md](docs/design.md) records why the review is built the way it
is, and what comes next.
