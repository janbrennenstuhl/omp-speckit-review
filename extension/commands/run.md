---
description: "Review the feature's spec, plan and tasks against the repository it will change"
---

# Spec review

## User input

$ARGUMENTS

## Steps

1. Read `skill://speckit-review` and follow it. Pass the user input above as
   the skill's arguments, unchanged. If the input is empty, pass no arguments:
   the skill resolves the feature directory itself.
2. If `skill://speckit-review` cannot be read, the omp plugin is not
   installed. Tell the user to install it from
   `https://github.com/janbrennenstuhl/omp-speckit-review` and stop. Do not run a review
   without the skill.

This command only starts the review. All instructions are in the skill.
