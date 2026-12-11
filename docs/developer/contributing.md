# Contributing

## Linking a pull request to its issue

A pull request's description names its issue in one of three ways:

- `Closes #N` when the pull request finishes issue N. GitHub closes the issue when the pull request merges. `Fixes #N` and `Resolves #N` work the same way.
- `Part of #N` when it completes one step of a multi-step issue. The issue stays open, and the last step's pull request uses `Closes #N`.
- `No issue` on a line of its own when there is none, for example a release.

The workflow `.github/workflows/issue-link.yml` fails a pull request whose description contains none of these; it re-runs when the description is edited. It calls metaseed's `issue-link` workflow, pinned to a metaseed commit, so both repositories run the same check rather than two copies of it. Pull requests from the `renovate/` and `dependabot/` branches are exempt, because their bots do not write descriptions; Renovate pushes with a personal token, so its pull requests cannot be told apart by author, only by branch. `tests/test_pr_issue_link.py` pins the workflow.

## Running the tests

`make test` runs the suite against the Postgres test database at `localhost:7432` (`METASEED_HUB_TEST_DB_URL` points it elsewhere, for example a separate database per parallel run). The tests run with the settings CI uses: the checkout's `.env`, which holds a deployment's or a developer's values, is not read, so a setting such as `ADMIN_ROLE` there cannot change a test's outcome (#365). A test that depends on a setting sets it itself.
