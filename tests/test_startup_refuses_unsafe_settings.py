"""Outside debug mode the hub refuses to start with development security settings.

The secret key encrypts the session cookie, the issuer decides who can sign in,
and the admin role decides who administers the hub. Their development defaults
are public or permissive, so a deployment missing one of them must not come up
(docs/administration.md, *Security warnings*).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from metaseed_hub.config import DEFAULT_SECRET_KEY, Settings, get_settings, startup_refusals
from metaseed_hub.main import create_app

_ADMIN_URN = "urn:mace:surf.nl:sram:group:example:hub:hub-admin"
_DEPLOYED = {
    "secret_key": "a-generated-secret-for-this-test",  # noqa: S106
    "oidc_issuer": "https://sso.example.org",
    "oidc_client_id": "hub",
    "oidc_client_secret": "client-secret-for-this-test",  # noqa: S106
    "admin_role": _ADMIN_URN,
}


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        **_DEPLOYED,
        "debug": False,
        "keycloak_url": "",
        "keycloak_realm": "",
        "keycloak_client_id": "",
        "keycloak_client_secret": "",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


def test_a_configured_deployment_has_nothing_to_refuse() -> None:
    assert startup_refusals(_settings()) == []


def test_the_default_secret_key_is_refused() -> None:
    (reason,) = startup_refusals(_settings(secret_key=DEFAULT_SECRET_KEY))
    assert "SECRET_KEY" in reason


def test_the_development_issuer_is_refused() -> None:
    unconfigured = _settings(oidc_issuer="", oidc_client_id="", oidc_client_secret="")
    (reason,) = startup_refusals(unconfigured)
    assert "OIDC_ISSUER" in reason


def test_a_bare_admin_role_is_refused() -> None:
    """A bare name matches that group in every collaboration."""
    (reason,) = startup_refusals(_settings(admin_role="admin"))
    assert "ADMIN_ROLE" in reason


def test_debug_mode_refuses_nothing() -> None:
    settings = _settings(debug=True, secret_key=DEFAULT_SECRET_KEY, admin_role="admin")
    assert startup_refusals(settings) == []


@pytest.fixture
def _undebugged_defaults(monkeypatch: pytest.MonkeyPatch):
    """The environment of a deployment that forgot its settings."""
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv("SECRET_KEY", DEFAULT_SECRET_KEY)
    monkeypatch.setenv("ADMIN_ROLE", "admin")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.mark.usefixtures("_undebugged_defaults")
def test_the_application_does_not_start_with_them() -> None:
    with (
        pytest.raises(RuntimeError, match="SECRET_KEY"),
        TestClient(create_app()),
    ):
        pass


def test_make_dev_listens_on_this_machine_only() -> None:
    """The development key is public, so the dev server must not be reachable."""
    makefile = (Path(__file__).resolve().parent.parent / "Makefile").read_text()
    dev = makefile.split("\ndev:", 1)[1].split("\n\n", 1)[0]
    assert "--host 127.0.0.1" in dev
    assert "0.0.0.0" not in dev  # noqa: S104


def test_the_production_configuration_passes() -> None:
    """A release must not stop the hosted hub: its role sets all three."""
    import yaml

    ansible = Path(__file__).resolve().parent.parent / "ansible"
    variables = yaml.safe_load((ansible / "group_vars" / "all.yml").read_text())
    env = (ansible / "roles" / "metaseed-hub" / "templates" / "env.j2").read_text()
    for line in (
        "SECRET_KEY={{ secret_key }}",
        "OIDC_ISSUER={{ oidc_url }}",
        "ADMIN_ROLE={{ admin_role }}",
        "DEBUG=false",
    ):
        assert line in env
    settings = _settings(
        oidc_issuer=variables["oidc_url"],
        admin_role=variables["admin_role"],
    )
    assert startup_refusals(settings) == []


def test_every_ci_job_that_starts_the_app_can_start_it() -> None:
    """The selenium job ran the development stack without DEBUG, the app refused
    to start, and every browser test on main failed from #333 on unnoticed."""
    import yaml

    workflow = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "ci.yml"
    jobs = yaml.safe_load(workflow.read_text())["jobs"]
    starting = {
        name: job
        for name, job in jobs.items()
        if any("uvicorn metaseed_hub.main:app" in str(s.get("run", "")) for s in job["steps"])
    }
    assert starting, "no CI job starts the app; the pattern no longer matches"
    for name, job in starting.items():
        env = job.get("env", {})
        deployed = {"SECRET_KEY", "OIDC_ISSUER", "ADMIN_ROLE"} <= env.keys()
        assert str(env.get("DEBUG")).lower() == "true" or deployed, name


def test_a_ci_job_does_not_leave_the_app_writing_to_a_closed_step() -> None:
    """A background app whose output nobody reads blocks once the pipe fills."""
    import yaml

    workflow = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "ci.yml"
    for job in yaml.safe_load(workflow.read_text())["jobs"].values():
        for step in job["steps"]:
            for line in str(step.get("run", "")).splitlines():
                if "uvicorn metaseed_hub.main:app" in line and line.rstrip().endswith("&"):
                    assert ">" in line and "2>&1" in line, line
