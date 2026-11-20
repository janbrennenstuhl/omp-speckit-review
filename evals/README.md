# Evals

The evals answer one question: **does the skill find what a careful human
reviewer found, without inventing things?**

A case pins one commit of a real repository where a human reviewed a Spec Kit
feature before implementation. The case lists what the human found. The harness
checks out that commit, runs the skill on it blind, and compares.

Everything here is Python 3.9+ with the standard library only.

```sh
python3 evals/eval.py validate                       # check all case files
python3 evals/eval.py run aib-510-service-icons      # run once with two verifiers
python3 evals/eval.py run aib-510-service-icons --config single --runs 3 --max-cost 20
python3 evals/eval.py summary                        # compare configurations
python3 evals/eval.py trace aib-510-service-icons evals/results/<case>/<config>/<run>
python3 -m unittest discover -s evals/tests          # the harness's own tests
```

## What a run does

1. Clones the case's repository once into `evals/.cache/` and checks out the
   head commit in a fresh worktree.
2. Runs `omp -p --mode json --no-session` in that worktree with the prompt in
   `prompts/run.md`. The skill writes `findings.json` and `report.md`.
3. Grades `findings.json` and writes everything to
   `evals/results/<case>/<config>/<run>/`.

`evals/.cache/` and `evals/results/` are not committed.

Flags worth knowing: `--source <path>` clones from a local checkout instead of
the network. `--keep` keeps the worktree. `--dry-run` prints the omp command.
`--omp-arg` passes one extra argument to omp and can be repeated. `OMP_BIN`
names the omp binary.

## What is measured

| Measure | Meaning |
|---|---|
| Must recall | Share of the `must` items the skill reported as findings. The headline number |
| All recall | Share of all expected items reported as findings |
| With questions | As above, but an item the skill raised as a question also counts |
| Extras | Findings that match no expected item. Not wrong by definition; a human labels them |
| Precision | Matched and valid findings over all labelled findings. Only shown when every extra has a label |
| Anchors | Share of findings whose artifact path, line, quote and evidence paths exist in the checkout. Needs no human |
| Forbidden hits | On a control case: findings that report a problem the commit already fixed |
| Judge fail | Share of judge calls that failed, from the run's `judge.json`. High values mean the judge model is overloaded |
| Leaks | The run touched the answer key. The run does not count |

Built-in configurations: `dual`, `single`, `dual-fulljudge` (`judge=full`)
and `dual-nojudge` (`judge=off`). Compare `dual` with `dual-nojudge` to see
what the judge is worth on your setup. Add your own in `evals/configs.json`, from
`configs.example.json`.

A run is not deterministic. Run each configuration at least three times and
read the range, not one number.

### Where a missed item was lost

A miss can happen at any stage, and each stage needs a different fix. `trace`
reads the files of a finished run and names, for each expected item, the last
stage that still had it. It needs no new run.

| Stage reported by `trace` | Meaning | Where to look |
|---|---|---|
| `not extracted` | No claim sits on the item's artifact lines | `references/claims.md` |
| `extracted, never raised` | The claim exists, and no verifier raised or confirmed it | `references/passes.md`: the pass in the item's `pass` field, and whether the claim was checked at all |
| `never raised; claims on these lines marked true` | A verifier marked claims on these lines as correct. The claim may be too coarse to carry the problem, or it was confirmed without a real check | The pass's procedure; the `held` evidence |
| `possibly raised, check by hand` | A candidate sits on the item's lines but shares neither evidence nor keywords with it. Usually it is about something else | Read the candidate's title in the output |
| `lost in merging` | A probe raised it; it is not in `candidates.json` | Step 5 of the playbook |
| `lost after merging` | It is in `candidates.json`, but in no finding, no question and not under `dropped` | `references/report.md`: every candidate must have one fate |
| `reported in another form` | The arbiter made a finding or question from it that the grader did not match | Usually a grading matter: use `matches.json` |
| `dropped by the arbiter` | Dropped with a reason | Read the reason. The arbiter may be right |
| `question` | Raised as a question, not as a finding | Often fine; the evidence was not found |

`trace` gives each candidate to the one expected item it matches best, and it
trusts what a candidate says (a shared evidence file, the keywords) more than
where it is anchored. Two expected items can sit on neighbouring lines.

The trace header also shows the size of each verifier's worksheets. An empty
worksheet means that procedure pass did not run, whatever the `held` list says.

Attribution is a heuristic. When a line of the trace surprises you, read the
candidate's title before you believe it.

Read one trace as a hint, not as a rule. Change the playbook only when the
same stage loses items across several runs or cases.

### How matching works

`grade` scores each finding against each expected item from three signals:
the artifact anchor (same file and within six lines), a shared evidence file,
and the item's keywords. A match needs two signals; the line alone or the
words alone are not enough.

**Confirm the matches.** `grade` prints every match with the finding's title.
Read them. Two different problems can share a line, an evidence file and most
of their words, and the matcher will pair them. A wrong match goes into
`matches.json` as `"F17": null`. Do not quote a recall number from matches
nobody has read.

**Label the extras.** An unmatched finding is not a wrong finding. The human
reviewer of a case found what one person found in one sitting. Check each
extra against the repository and label it in `labels.json`. A case's expected
list measures recall; only the labels say whether the rest is signal or
noise.

Scores between 0.35 and 0.55 are reported as `uncertain` and count as
unmatched, when the finding shares at least a keyword or an evidence file
with the item. A nearby line alone is not listed. Two ways to settle them:

- **The judge role.** `python3 evals/eval.py adjudicate <case> <findings.json> --run`
  asks omp's `judge` role, for example a local decision model, to map each
  unmatched finding to a missed item or to none. It writes `matches.json`
  beside the review directory. Spot-check that file.
- **By hand.** Write `matches.json` yourself: `{"F3": "G6", "F5": null}`.

Then run `grade` again. It picks up `matches.json` and `labels.json` from the
run directory. `labels.json` labels the extras:
`{"F5": "valid", "F7": "invalid", "F8": "duplicate"}`.

### Blindness

The skill must not see the answers. The harness:

- signs the GitHub CLI out for the run (empty `GH_CONFIG_DIR`, no tokens);
- tells the run to stay inside the checkout and off the network;
- scans the transcript and the output for the pull request number, the review
  comment IDs and the path of the case files, and marks the run as leaked.

This is detection, not a sandbox. If omp can reach the web in your setup, the
scan is what protects the numbers.

## Case format

`cases/<id>/case.json`:

| Field | Meaning |
|---|---|
| `id` | Same as the directory name |
| `repo`, `head` | Repository URL and the full commit the human reviewed |
| `base` | The commit that holds the existing behavior, usually the merge base with the default branch. Optional |
| `fetch_ref` | A ref that contains `head` when no branch does, for example `refs/pull/510/head` |
| `feature_dir` | The Spec Kit feature directory |
| `split` | `dev` or `holdout`. See "Keeping the evals honest" |
| `control` | `true` for a commit where the listed problems are fixed |
| `source` | Where the expected items come from, and their status |
| `expected` | What the skill should find |
| `forbidden` | Control cases only: problems this commit has fixed |

Each `expected` item:

| Field | Meaning |
|---|---|
| `id` | `G1`, `G2`, ... |
| `must` | `true` when missing it would let a real defect or real wasted work through |
| `pass` | The pass that should find it |
| `summary` | The problem in neutral words: what collides with what |
| `artifact` | One or more `{path, line, end_line?}` anchors. List every place the artifacts state the thing |
| `evidence` | The repository lines that collide with it |
| `keywords` | Three to six terms a correct finding will contain, such as identifiers and field names |
| `must_mention` | Optional. Terms of which a finding must contain at least one to be about this item. Use it when another problem shares the item's lines and vocabulary. Without one of the terms a pair is never matched automatically; it is listed as uncertain |
| `source` | Link to the human's comment |

## Adding a case

Good sources, best first:

1. **Human review of a spec pull request.** The comments on files under
   `specs/` are the expected items, and the commit each comment was made on is
   the case head.
2. **Escaped defects.** A bug, a late review comment or a convergence task
   that traces back to a statement in the spec. Use the spec commit as head.
3. **Controls.** The approved head of a pull request from source 1. Its
   `forbidden` list is the problems that were fixed.
4. **Seeded defects.** Take an approved spec and inject a known problem: a
   wrong field name in an example, a new application-wide header, a test task
   that needs a tool the harness lacks. Cheap, but synthetic; keep them apart
   from real cases when you report numbers.

For source 1, start from the comments:

```sh
python3 evals/eval.py mine <owner>/<repo> <pull request number>
```

This writes one draft case per reviewed commit. Then, for each draft:

1. Merge comments that report the same problem.
2. **Verify every item against the repository at `head`.** Open the artifact
   line and the evidence line. Drop what is preference or cannot be checked.
   A wrong expected item makes the skill look worse than it is.
3. Rewrite `summary` in neutral words. Do not copy the comment text.
4. Add every artifact anchor, the `evidence`, `keywords`, `pass` and `must`.
5. Set `base`, `title` and `split`. Remove `draft` and `verified: false`.
6. Run `python3 evals/eval.py validate`.

Record whether the author accepted each item once you know it, in
`source.status` or per item. A finding the author rejected with a good reason
should become `must: false` or be removed.

## Keeping the evals honest

- **Do not tune the skill to a case.** The playbook must stay general. A test
  fails when the skill's text names a file from a case's evidence.
- **Hold cases out.** Mark some cases `holdout` and never read their results
  while editing the skill. With fewer than five cases, every number is an
  anecdote; say so when you quote one.
- **Record baselines.** Before trusting a number, run `speckit-analyze` alone
  on the same commit and note what it finds from the expected list.
- **Add the misses.** Every later human finding the skill missed becomes a
  new expected item or a new case.

## Calibrating the judge

The judge's thresholds in `skills/speckit-review/references/judge.md` are
starting values. The question to answer first is not which threshold is right
but whether the judge's answers carry information at all.

```sh
python3 evals/eval.py calibrate evals/results/<case>/<config>/<run>
```

`calibrate` sets each judge answer of a run beside what the rest of the run
decided:

- **J1** lists each claim with the judge's probability, so you can label by
  hand whether the change really is cross-cutting. If every answer is above
  the threshold, the judge separates nothing.
- **J2** shows, for each pair, whether the two candidates ended in the same
  finding.
- **J3** shows, for each candidate, what the arbiter made of it after
  re-checking the repository. A candidate the judge called `unrelated` that
  the arbiter kept as a finding is a judge error, or a state that was cut too
  short to show the collision.

The arbiter's decision is the better signal, because it reads the code. Keep a
judge question only if its answers agree with the arbiter clearly more often
than chance, over several runs. Otherwise run with `judge=lean` or `judge=off`
and save the calls.

## Results so far

One line per measurement. A single run is an anecdote; it is recorded so that
later numbers have something to stand against.

| Date | Case | Config | Runs | Must recall | All recall | Findings | Extras | Anchors | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 2026-11-20 | `aib-510-service-icons` | `dual` | 1 | 3/6 | 4/8 | 12 | 8, one verified valid | 12/12 | Judge off: the harness prompt forbade "the network". 985 claims; verifier A left 487 unchecked. Findings capped at 12. G3 raised by verifier B, turned into a question by the arbiter. G4, G5, G7 raised by neither verifier |
| 2026-11-20 | `aib-510-service-icons` | `dual` | 1 | 3/6 (4/6 with questions) | 5/8 | 19 | 14: 8 verified valid, 0 invalid, 6 not checked | 19/19 | After the claim, worksheet and judge changes. Matches confirmed by title: G2, G4, G5, G6, G8 as findings; G7 as a question with the same input the reviewer named. G1 not found: the verifiers listed other consumers of the policy, not the one that breaks. G3: every fact was found, but no verifier concluded that the extension is unneeded; the arbiter raised a related scope finding (F11). 223 claims; held 148/148 cite a real line; judge 46 calls, none failed, about 39 s. 34.7 minutes |

The two rows are not a before-and-after measurement. Each is one run, several
things changed between them, and the playbook was changed after reading the
first run's misses on this same case.

Not measured yet: `speckit-analyze` alone on the same commit, more than one
run per configuration, any case other than this one.

## Current cases

| Case | Source | Expected | Split |
|---|---|---|---|
| `aib-510-service-icons` | Human review of a spec pull request, nine comments, verified at head | 8 (6 must) | dev |

There is no control case and no holdout case yet.
