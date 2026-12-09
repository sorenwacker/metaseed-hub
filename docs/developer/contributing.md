# Contributing

## Linking a pull request to its issue

A pull request's description names its issue in one of three ways:

- `Closes #N` when the pull request finishes issue N. GitHub closes the issue when the pull request merges. `Fixes #N` and `Resolves #N` work the same way.
- `Part of #N` when it completes one step of a multi-step issue. The issue stays open, and the last step's pull request uses `Closes #N`.
- `No issue` on a line of its own when there is none, for example a release.

The workflow `.github/workflows/issue-link.yml` fails a pull request whose description contains none of these; it re-runs when the description is edited. It calls metaseed's `issue-link` workflow, pinned to a metaseed commit, so both repositories run the same check rather than two copies of it. Pull requests from the `renovate/` and `dependabot/` branches are exempt, because their bots do not write descriptions; Renovate pushes with a personal token, so its pull requests cannot be told apart by author, only by branch. `tests/test_pr_issue_link.py` pins the workflow.
