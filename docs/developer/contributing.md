# Contributing

## Linking a pull request to its issue

A pull request's description names its issue in one of three ways:

- `Closes #N` when the pull request finishes issue N. GitHub closes the issue when the pull request merges. `Fixes #N` and `Resolves #N` work the same way.
- `Part of #N` when it completes one step of a multi-step issue. The issue stays open, and the last step's pull request uses `Closes #N`.
- `No issue` on a line of its own when there is none, for example a release.

The workflow `.github/workflows/issue-link.yml` fails a pull request whose description contains none of these; it re-runs when the description is edited. It calls metaseed's `issue-link` workflow, pinned to a metaseed commit, so both repositories run the same check rather than two copies of it. Pull requests from the `renovate/` and `dependabot/` branches are exempt, because their bots do not write descriptions; Renovate pushes with a personal token, so its pull requests cannot be told apart by author, only by branch. `tests/test_pr_issue_link.py` pins the workflow.

## Running the tests

`make test` runs the suite against the Postgres test database at `localhost:7432` (`METASEED_HUB_TEST_DB_URL` points it elsewhere, for example a separate database per parallel run). The tests run with the settings CI uses: the checkout's `.env`, which holds a deployment's or a developer's values, is not read, so a setting such as `ADMIN_ROLE` there cannot change a test's outcome (#365). A test that depends on a setting sets it itself.

## Testing against the next metaseed

The hub runs the metaseed version its lockfile names, so its tests say nothing about a metaseed change that is merged but not released. `make next` runs the hub on `localhost:7001` in a container with metaseed's main branch: it builds the wheels of a metaseed checkout (`METASEED_DIR`, default `../metaseed`) as a release builds them, installs them over the locked environment as a deployment installs the hub (`uv sync --frozen`, then `alembic upgrade head`), and serves it against the running development stack (`make up` first). The browser tests then run against it as against `make dev` (`uv run pytest -m selenium`). Run it before a metaseed release: what fails is what the hub must change when it takes that release.

Inside the container, `localhost:7080`, `:7432` and `:7379` are forwarded to the host, so the sign-in issuer is `http://localhost:7080` for the browser and the hub alike. The port is published on the host's `127.0.0.1` only, as `make dev` binds it, since the development `SECRET_KEY` is public. The image holds no `.env`; the settings are passed when the container starts. Stop it with `docker stop metaseed-hub-next`.

## Tutorial screenshots

A tutorial's screenshots come from the browser walk that tests it (`tests/test_selenium_tutorial_*.py`, naming its page in `SLUG` and its screenshots in `SHOTS`). `make tutorial-screenshots` runs the walks against a stack of their own: it brings up Postgres, Redis and Keycloak from `docker-compose.ci.yml` as the compose project `metaseed-hub-tutorial` on ports 17432, 17379 and 17080, migrates the database, serves the hub on `localhost:7001` against it, runs the walks with `HUB_TUTORIAL_SCREENSHOTS` set, and removes the stack and its volumes afterwards, also when a walk fails. The development stack is not touched, so the screenshots show none of a developer's datasets or notifications. Stop `make dev` first: the hub's port is the one the development realm lets Keycloak redirect to. Every password is generated for the run and passed through the environment, never written to a file.

A walk signs in as the two people it creates in that Keycloak with fresh passwords (`tests/tutorial_people.py`), which needs the Keycloak admin's credentials. CI's browser job has them, so it walks the tutorials too, without saving screenshots; without them a walk is skipped. `tests/test_tutorials_run.py` fails when a tutorial shows other screenshots than its walk takes, when one is missing, or when the page is not in the navigation. `uv run python scripts/tutorial_stack.py -- <command>` runs any other command against the same throwaway stack.

A walk finds each control by the name its tutorial gives it. The tutorial sets the names of controls, tabs and fields in bold, and `tests/test_tutorials_run.py` fails when a bold name is spelled nowhere in the walk: a walk that found a button by its test id passed while the button read otherwise than the page says. `_named` in the walk finds a control by its selector and fails when it does not show the tutorial's name. A name the walk does not reach, such as a role the page mentions but does not give, is listed in the walk's `UNWALKED` with the reason, and the gate fails on an entry the page no longer names or the walk now spells. The same rule holds in metaseed.

## A test fails when the code is wrong

A passing test is evidence only if the same test fails on broken code. Each way a test can pass regardless of what the code does has a gate:

- A test checks something: `tests/test_every_test_can_fail.py` fails on an unconditional `pytest.mark.skip` and on a test with no `assert`, `raise` or checking call.
- A test runs one of its checks: an assert in a loop over a collection that turns out empty, or behind a branch the run does not take, never executes. `tests/executed_asserts.py` counts the asserts each test passes (pytest's `pytest_assertion_pass` hook, switched on by `enable_assertion_pass_hook` in `pyproject.toml`) and fails a passing test that contains an `assert` yet executed none. Parametrise over the cases that have something to check. Bytecode cached before that setting holds assertions without the hook, so every test then fails this way: delete `tests/__pycache__` once.
- An assertion does not accept the failure it rules out: the same gate file fails on an assertion that offers `"error" in ...` as an alternative.
- A skip is for an environment that cannot run the test (an unset opt-in service such as F-UJI); the gate file lists the files allowed to call `pytest.skip`.
- An expected exception is named precisely: `pytest.raises(ValueError)` also passes on a `ValueError` from a mistyped setup line, so broad types need `match=` (ruff `PT011`).

metaseed holds its tests to the same rules (its `docs/development/testing.md`); `tests/executed_asserts.py` is a copy of metaseed's, since metaseed does not ship its tests.

## Where Renovate runs

Renovate runs from this repository's own workflow, `.github/workflows/renovate.yml`, daily (UTC) and on demand from the Actions tab (**Renovate > Run workflow**), reading `renovate.json`. It needs one secret, `RENOVATE_TOKEN`: a fine-grained personal access token, since pull requests opened with the workflow's own `GITHUB_TOKEN` trigger no other workflows, so the CI gate would never run on an update and nothing could auto-merge.

Renovate refuses a configuration with an invalid setting and ends the run without updating anything, and the run still finishes green. That is how this repository went without a single Renovate update from 2026-08-25 to 2026-12-12: a rule named a manager, `uv`, that Renovate does not have (it reads `pyproject.toml` and `uv.lock` with `pep621`) (#145). The configuration is therefore checked with Renovate's own `renovate-config-validator --strict`: by `.github/workflows/renovate-config.yml` on every pull request that changes it, and as the first step of the scheduled run, which fails instead of passing quietly. `tests/test_renovate_config.py` fails when either check is removed.

A token that may not write fails the same quiet way, after the configuration is read: from 2026-12-12 every run here logged `Error updating branch` (`Permission to sorenwacker/metaseed-hub.git denied`) and `Could not ensure issue` (a 403 creating the Dependency Dashboard), and finished green (#386). The workflow has Renovate write its warnings and errors to `/tmp/renovate.log` (`LOG_FILE`, `LOG_FILE_LEVEL: warn`, passed into Renovate's container through the action's `env-regex`), and its last step fails the run when the file is missing or names one of those errors or a 403; `tests/test_renovate_config.py` fails when that step is removed. The fix for such a run is the token: the fine-grained token behind `RENOVATE_TOKEN` needs read and write access to *Contents*, *Pull requests*, *Issues* and *Workflows*, and read access to *Dependabot alerts*.
