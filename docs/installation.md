# Installation

[← Back to README](../README.md)

You need [omp](https://github.com/can1357/oh-my-pi) and git.

There are two parts:

| Part | What it gives you | Install |
|---|---|---|
| **omp plugin** | The review and remediation skills and four agents | Once per user |
| **Spec Kit extension** | `/speckit.spec-review.run`, `/speckit.spec-review.remediate`, and an optional hook after `/speckit.tasks` | Once per project, optional |

## 1. The omp plugin

```sh
git clone https://github.com/janbrennenstuhl/omp-speckit-review
omp plugin link ./omp-speckit-review
```

`omp plugin link` links the clone into omp's plugin directory. omp loads the
skills and the agents from it, and `git pull` in the clone updates them.

Check it:

```sh
omp plugin list
```

Remove it:

```sh
omp plugin uninstall omp-speckit-review
```

## 2. Model roles

Set a model for each role in `~/.omp/agent/config.yml`. See
[Models](models.md) for what each role needs and which models to start with.

## 3. The Spec Kit extension (optional)

In a Spec Kit project that uses the omp integration:

```sh
specify integration install omp      # if the project does not use it yet
specify extension add --dev <path to the clone>/extension
```

This needs Spec Kit 0.11.7 or later. It adds three things:

- the command `/speckit.spec-review.run`, which starts the read-only review and
  passes its arguments to `speckit-review`;
- the command `/speckit.spec-review.remediate`, which triages `findings.json`
  and updates artifacts in the feature directory via `speckit-remediate`;
- an **optional** `after_tasks` hook. When `/speckit.tasks` finishes, Spec Kit
  offers the review and you decide. It never runs unasked, because a review
  takes time and money.

Decline the hook if you want a clean context, and run
`/speckit.spec-review.run` later in a fresh session.

Remove it:

```sh
specify extension remove spec-review
```
