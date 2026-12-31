"""Run a command against a throwaway hub stack, the tutorial walks by default.

A tutorial's screenshots must not show the developer's own datasets,
notifications or whichever realm their Keycloak imported first, which is what
the stack of ``make up`` holds. This brings up a stack of its own from
``docker-compose.ci.yml`` under the compose project ``metaseed-hub-tutorial``,
on ports that do not clash with ``make up``, migrates its database, starts the
hub on :7001 against it, runs the command, and removes the stack and its
volumes afterwards, also when the command fails or the run is interrupted.

Every password is generated for the run and passed through the environment;
none is written to a file. The hub's client secret is the development realm's,
read from ``docker/keycloak-realm.json`` as the browser tests read it. The
command gets ``KEYCLOAK_ADMIN_USER``/``KEYCLOAK_ADMIN_PASSWORD`` so that a walk
can create the people it signs in as (``tests/tutorial_people.py``).

Usage:
    uv run python scripts/tutorial_stack.py              # the tutorial walks
    uv run python scripts/tutorial_stack.py -- <command>  # anything else
"""

from __future__ import annotations

import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REALM = ROOT / "docker" / "keycloak-realm.json"
COMPOSE = [
    "docker",
    "compose",
    "-p",
    "metaseed-hub-tutorial",
    "-f",
    str(ROOT / "docker-compose.ci.yml"),
]

#: The hub's port is the one the development realm lets Keycloak redirect to.
HUB_PORT = 7001
POSTGRES_PORT = 17432
REDIS_PORT = 17379
KEYCLOAK_PORT = 17080

#: ``uv run`` with every extra, as CI installs: a plain ``uv run`` syncs the
#: environment to the default groups and drops the dev extra, Selenium with it.
UV_RUN = ["uv", "run", "--all-extras"]

#: What runs when no command is given: the walks, saving their screenshots.
WALKS = [*UV_RUN, "pytest", "-m", "selenium", "tests", "-k", "tutorial", "-q"]


def _client_secret() -> str:
    """The hub client's secret in the development realm."""
    realm = json.loads(REALM.read_text())
    return str(next(c["secret"] for c in realm["clients"] if c["clientId"] == "metaseed-hub"))


def _busy(port: int) -> bool:
    with socket.socket() as probe:
        return probe.connect_ex(("127.0.0.1", port)) == 0


def _wait_for(url: str, seconds: int) -> None:
    """Wait until ``url`` answers 200, or exit saying which service did not start."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as response:  # noqa: S310 - a local URL this script builds
                if response.status == 200:
                    return
        except OSError:
            pass
        time.sleep(2)
    sys.exit(f"{url} did not answer within {seconds} s")


def main(argv: list[str]) -> int:
    """Bring the stack up, run the command against it, take it down."""
    command = argv[argv.index("--") + 1 :] if "--" in argv else WALKS
    busy = [port for port in (HUB_PORT, POSTGRES_PORT, REDIS_PORT, KEYCLOAK_PORT) if _busy(port)]
    if busy:
        sys.exit(
            f"ports in use: {busy}; stop what listens there first "
            f"(the hub of `make dev` uses {HUB_PORT})"
        )

    db_password = secrets.token_urlsafe(24)
    stack = {
        **os.environ,
        "POSTGRES_USER": "metaseed",
        "POSTGRES_PASSWORD": db_password,
        "POSTGRES_DB": "metaseed_hub",
        "KEYCLOAK_ADMIN_USER": "admin",
        "KEYCLOAK_ADMIN_PASSWORD": secrets.token_urlsafe(24),
        "POSTGRES_PORT": str(POSTGRES_PORT),
        "REDIS_PORT": str(REDIS_PORT),
        "KEYCLOAK_PORT": str(KEYCLOAK_PORT),
    }
    keycloak = f"http://localhost:{KEYCLOAK_PORT}"
    hub_env = {
        **stack,
        "DATABASE_URL": f"postgresql+asyncpg://metaseed:{db_password}@localhost:{POSTGRES_PORT}/metaseed_hub",
        "REDIS_URL": f"redis://localhost:{REDIS_PORT}/0",
        # OIDC_* rather than KEYCLOAK_*: they take precedence, also over a
        # developer's .env, which the settings read too.
        "OIDC_ISSUER": f"{keycloak}/realms/metaseed",
        "OIDC_CLIENT_ID": "metaseed-hub",
        "OIDC_CLIENT_SECRET": _client_secret(),
        "KEYCLOAK_URL": keycloak,
        "APP_URL": f"http://localhost:{HUB_PORT}",
        "HUB_BASE_URL": f"http://localhost:{HUB_PORT}",
        "HUB_TUTORIAL_SCREENSHOTS": str(ROOT / "docs" / "images" / "tutorials"),
        # The development stack: a localhost issuer and the public SECRET_KEY,
        # which the app refuses outside debug mode (docs/administration.md).
        "DEBUG": "true",
    }

    hub = None
    log = Path(tempfile.mkdtemp(prefix="hub-tutorial-")) / "hub.log"
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        subprocess.run(
            [*COMPOSE, "up", "-d", "postgres", "redis", "keycloak"], env=stack, check=True
        )  # noqa: S603 - docker with arguments this script builds
        _wait_for(f"{keycloak}/realms/metaseed", 240)
        subprocess.run([*UV_RUN, "alembic", "upgrade", "head"], cwd=ROOT, env=hub_env, check=True)  # noqa: S603, S607 - uv from the developer's PATH
        with log.open("w") as out:
            hub = subprocess.Popen(  # noqa: S603 - uvicorn with arguments this script builds
                [
                    *UV_RUN,
                    "uvicorn",
                    "metaseed_hub.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(HUB_PORT),
                ],  # noqa: S607 - uv from the developer's PATH
                cwd=ROOT,
                env=hub_env,
                stdout=out,
                stderr=subprocess.STDOUT,
            )
        _wait_for(f"http://localhost:{HUB_PORT}/api/health", 60)
        print(f"hub on :{HUB_PORT} against the throwaway stack; its log is {log}", flush=True)
        return subprocess.run(command, cwd=ROOT, env=hub_env, check=False).returncode  # noqa: S603 - the developer's own command
    finally:
        if hub is not None:
            hub.terminate()
            hub.wait(timeout=30)
        subprocess.run([*COMPOSE, "down", "-v"], env=stack, check=False)  # noqa: S603 - docker with arguments this script builds


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
