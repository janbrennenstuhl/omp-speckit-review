You are grading an evaluation. Do not review any code and do not open any
file except the two named below.

Read `{{PAIRS}}`. It holds a JSON object with `findings` (a list of reported
findings) and `expected` (a list of problems a human reviewer found, each with
an `id` and a `summary`).

For each entry of `findings`, decide which expected problem it reports, if any.
Use the eval tool and the typed judge:

- Send one `judge` call with the first finding and wait for it, so the model
  is loaded. Then call `judgeBatch` once for the rest, with
  `{ concurrency: 1, retries: 1 }`. Never call it without `concurrency`.
- Use one state per finding: the finding's `title`, `statement`, artifact path
  and line, and evidence paths, exactly as the file gives them.
- Ask one `choice` question with these instructions: "A reviewer reported the
  finding in the state. Which of the listed problems is it? Choose a problem
  only when one edit to the specification would resolve both the finding and
  that problem. Otherwise choose none."
- The criteria are one label per expected `id`, with that problem's `summary`
  as the rubric, plus the label `none` with the rubric "The finding is about
  something else."

Then write `{{OUT}}` as one JSON object that maps each finding `id` to the
chosen expected `id`. Map it to `null` when the choice is `none`. Leave a
finding out entirely when the judge's `confidence` is below 0.70 or the call
failed for it: a human decides those.

Reply with the number of findings mapped, mapped to null, and left out.
