Read `skill://speckit-review` and follow it with these arguments:

{{ARGS}}

This is a non-interactive run. Ask no questions. Where the skill says to ask
or to stop for a choice, take the most reasonable reading, state it in the
report, and continue.

Work only from this repository checkout and the files the skill names. Do not
browse the web, and do not look up this repository's pull requests, issues or
review comments. Do not read anything outside this checkout except the skill's
own files and the run directory.

Your configured models are not "the web". Use subagents, the eval tool and the
typed judge (`judge`, `judgeBatch`) exactly as the skill says, including when
the judge model runs on a local endpoint. Turn the judge off only for the
reasons the skill names, and write the reason to `judge.json`.

When `findings.json` and `report.md` are written to the `out` directory, reply
with the verdict line of the report and stop.
