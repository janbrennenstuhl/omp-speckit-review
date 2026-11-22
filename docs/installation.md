# Installation

[← Back to README](../README.md)

You need [omp](https://github.com/can1357/oh-my-pi) and git.

There are two parts:

| Part | What it gives you | Install |
|---|---|---|
| **omp plugin** | The skill and its four agents | Once per user |
| **Spec Kit extension** | A `/speckit.spec-review.run` command and an optional hook after `/speckit.tasks` | Once per project, optional |

## 1. The omp plugin

```sh
git clone https://github.com/janbrennenstuhl/omp-speckit-review
omp plugin link ./omp-speckit-review
```

`omp plugin link` links the clone into omp's plugin directory. omp loads the
skill and the agents from it, and `git pull` in the clone updates them.

Check it:

```sh
omp plugin list
```

Remove it:

```sh
omp plugin uninstall omp-speckit-review
```

### Without the plugin system

`install.sh` links the skill into `~/.omp/agent/skills/` and the agents into
`~/.omp/agent/agents/` instead. It needs bash.

```sh
cd omp-speckit-review
./install.sh
```

| Option | Effect |
|---|---|
| `--copy` | Copy instead of linking |
| `--dir <path>` | Install into another omp agent directory or profile |
| `--force` | Move a real file or directory that is in the way to `~/.omp/agent/.speckit-review-backup/`, then install |
| `--uninstall` | Remove what the script installed |
| `--dry-run` | Show what would happen |

The script replaces an existing link, for example one left by another clone.
It stops when a real file or directory is in the way, unless you pass
`--force`.

Use the plugin **or** the script, not both. Two copies of the skill make omp
rename one of them.

## 2. Model roles

Set a model for each role in `~/.omp/agent/config.yml`. See
[Models](models.md) for what each role needs and which models to start with.

## 3. The Spec Kit extension (optional)

In a Spec Kit project that uses the omp integration:

```sh
specify integration install omp      # if the project does not use it yet
specify extension add --dev <path to the clone>/extension
```

This needs Spec Kit 0.11.7 or later. It adds two things:

- the command `/speckit.spec-review.run`, which starts the review and passes
  its arguments to the skill;
- an **optional** `after_tasks` hook. When `/speckit.tasks` finishes, Spec Kit
  offers the review and you decide. It never runs unasked, because a review
  takes time and money.

Decline the hook if you want a clean context, and run
`/speckit.spec-review.run` later in a fresh session.

Remove it:

```sh
specify extension remove spec-review
```
