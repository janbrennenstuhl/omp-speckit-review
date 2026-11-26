# Security Policy

## Supported versions

Only the latest release gets security fixes.

## Report a vulnerability

**Do not open a public issue.** Use GitHub's private reporting instead:

[Report a vulnerability](https://github.com/janbrennenstuhl/omp-speckit-review/security/advisories/new)

Please include:

- the speckit-review version (or commit) and the `omp` version,
- what an attacker controls (for example the content of a spec or of the
  repository) and what they gain,
- the steps or a minimal repository that reproduce it,
- the models behind your review roles, if the behavior depends on the model.

## What counts

speckit-review reads spec artifacts and code that it must not trust. Its
[read-only rule](docs/how-it-works.md#three-rules) is the security boundary.
Reports that break it are in scope, for example:

- Content in a spec, a plan, a task list or the code makes the review change a
  tracked file, commit, push or comment.
- The review writes outside its run directory, or outside `out=<dir>` when you
  give one.
- Reviewed content makes an agent use its shell for anything other than
  reading the repository and its Git history.
- Reviewed content makes the review hide or drop a real finding in a way that
  the report does not show (prompt injection against the result).
- The Spec Kit extension's hook runs the review without asking you.

## What does not count

- A wrong or a missed finding without an attacker. That is a normal bug: open
  an issue.
- Vulnerabilities in `omp`, in Spec Kit, or in a model provider. Report them to
  those projects.
- Code and artifacts that are sent to the model providers you configured. That
  is how the review works. See [docs/models.md](docs/models.md).
