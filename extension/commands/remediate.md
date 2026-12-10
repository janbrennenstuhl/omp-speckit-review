---
description: "Remediate findings and questions from a spec review by updating the feature's Spec Kit artifacts"
---

# Spec review remediation

## User input

$ARGUMENTS

## Steps

1. Read `skill://speckit-remediate` and follow it. Pass the user input above as
   the skill's arguments, unchanged. If the input is empty, pass no arguments:
   the skill resolves the latest review for the current feature itself.
2. If `skill://speckit-remediate` cannot be read, the omp plugin is not
   installed or needs an update. Tell the user to install or update it from
   `https://github.com/janbrennenstuhl/omp-speckit-review` and stop. Do not
   remediate without the skill.

This command only starts remediation. All instructions are in the skill.
