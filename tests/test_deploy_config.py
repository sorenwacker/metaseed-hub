"""Gates on the deployment templates so security config cannot silently regress.

The security response headers live in the nginx template (applied by ansible),
not in the app, so a unit test cannot observe them at runtime. Assert instead
that the template still declares each one -- a template edit that drops a header
fails here rather than in production.
"""

import re
from pathlib import Path

import pytest

_NGINX_TEMPLATE = (
    Path(__file__).resolve().parent.parent
    / "ansible"
    / "roles"
    / "metaseed-hub"
    / "templates"
    / "nginx.conf.j2"
)
_SERVICE_TEMPLATE = (
    Path(__file__).resolve().parent.parent
    / "ansible"
    / "roles"
    / "metaseed-hub"
    / "templates"
    / "metaseed-hub.service.j2"
)

_REQUIRED_HEADERS = [
    "Content-Security-Policy",
    "Strict-Transport-Security",
    "X-Frame-Options",
    "X-Content-Type-Options",
    "Referrer-Policy",
]


@pytest.mark.parametrize("header", _REQUIRED_HEADERS)
def test_nginx_declares_security_header(header: str) -> None:
    conf = _NGINX_TEMPLATE.read_text()
    assert f"add_header {header} " in conf, f"nginx template is missing {header}"


def test_nginx_hsts_has_long_max_age() -> None:
    conf = _NGINX_TEMPLATE.read_text()
    assert "max-age=31536000" in conf


def test_uvicorn_runs_with_proxy_headers() -> None:
    # Required so the app sees the real scheme behind the TLS-terminating proxy,
    # which the Secure-cookie and Origin-check logic depends on.
    unit = _SERVICE_TEMPLATE.read_text()
    assert "--proxy-headers" in unit
    assert "--forwarded-allow-ips" in unit


def test_csp_allows_no_external_script_origin() -> None:
    # Third-party scripts are self-hosted; the CSP must not re-open a CDN origin.
    conf = _NGINX_TEMPLATE.read_text()
    csp_line = next(line for line in conf.splitlines() if "Content-Security-Policy" in line)
    assert "unpkg" not in csp_line
    assert "http://" not in csp_line and "https://" not in csp_line


_HUB_TEMPLATES = (
    Path(__file__).resolve().parent.parent / "src" / "metaseed_hub" / "ui" / "templates"
)


_ROLE = Path(__file__).resolve().parent.parent / "ansible" / "roles" / "metaseed-hub"


def test_backup_timer_is_enabled_by_the_playbook() -> None:
    """Installing the units without enabling the timer yields no backups at all,
    which is invisible until a restore is needed."""
    tasks = (_ROLE / "tasks" / "main.yml").read_text()
    assert "metaseed-backup.service.j2" in tasks
    assert "metaseed-backup.timer.j2" in tasks
    assert "- metaseed-backup.timer" in tasks, "the backup timer is never enabled"


def test_backup_timer_catches_up_after_downtime() -> None:
    timer = (_ROLE / "templates" / "metaseed-backup.timer.j2").read_text()
    assert "Persistent=true" in timer, "a host down at the scheduled time skips the backup"


def test_backup_directory_is_not_world_readable() -> None:
    """Dumps contain every dataset in the hub."""
    tasks = (_ROLE / "tasks" / "main.yml").read_text()
    backup_task = tasks.split("Create backup directory", 1)[1].split("- name:", 1)[0]
    assert 'mode: "0700"' in backup_task


def test_no_hub_template_loads_a_cdn_script() -> None:
    """Hub templates must self-host JS, not reintroduce a supply-chain CDN origin."""
    offenders = [
        p.relative_to(_HUB_TEMPLATES).as_posix()
        for p in _HUB_TEMPLATES.rglob("*.html")
        if "unpkg.com" in p.read_text() or "cdn.jsdelivr" in p.read_text()
    ]
    assert not offenders, f"templates load an external CDN: {offenders}"


_MIN_HEADER_BUFFER_KB = 16


def _buffer_kb(conf: str, directive: str) -> int:
    # The last size on the directive line, in KB; 0 when the directive is absent.
    match = re.search(rf"^\s*{directive}\s+(?:\d+\s+)?(\d+)k;", conf, re.MULTILINE)
    return int(match.group(1)) if match else 0


def test_nginx_response_header_buffer_fits_the_session_cookies() -> None:
    # The sign-in callback sets the SRAM access and refresh tokens as cookies;
    # with nginx's default one-page buffer the 302 does not fit and the browser
    # sees 502 Bad Gateway (production, 261013).
    conf = _NGINX_TEMPLATE.read_text()
    assert _buffer_kb(conf, "proxy_buffer_size") >= _MIN_HEADER_BUFFER_KB
    assert _buffer_kb(conf, "proxy_busy_buffers_size") >= _MIN_HEADER_BUFFER_KB


def test_nginx_request_header_buffer_fits_the_session_cookies() -> None:
    # Every request after sign-in carries the same cookies back; the request
    # side needs the same headroom or nginx answers 400 instead.
    conf = _NGINX_TEMPLATE.read_text()
    assert _buffer_kb(conf, "large_client_header_buffers") >= _MIN_HEADER_BUFFER_KB


_GROUP_VARS = Path(__file__).resolve().parent.parent / "ansible" / "group_vars" / "all.yml"
_REALM = Path(__file__).resolve().parent.parent / "docker" / "keycloak-realm.json"


def test_the_deployed_admin_group_is_the_dev_realms_admin_group() -> None:
    """Production's ADMIN_ROLE names the group the dev admin user is in.

    SRAM renamed the admin group to metaseed-admin (261013) and production kept
    asking for the old URN, so nobody was admin. Dev and production must name
    the same group, or admin works in one and not the other.
    """
    import json

    import yaml

    deployed = yaml.safe_load(_GROUP_VARS.read_text())["admin_role"]
    realm = json.loads(_REALM.read_text())
    admin = next(u for u in realm["users"] if u["username"] == "admin")
    assert [f"/{deployed}"] == admin["groups"]


def test_documented_playbook_runs_start_in_the_ansible_directory() -> None:
    """ansible.cfg (pipelining, inventory) is read only from the directory ansible runs in.

    Run from the repository root, become_user failed on the host with
    "chmod: invalid mode: 'A+user:app:rx:allow'" (261014).
    """
    docs = Path(__file__).resolve().parent.parent / "docs"
    offenders = [
        str(page.relative_to(docs))
        for page in docs.rglob("*.md")
        if page.name != "REVIEW.md" and "ansible/deploy.yml" in page.read_text(encoding="utf-8")
    ]
    assert not offenders, f"run the playbook from ansible/: {offenders}"


def test_no_static_asset_is_versioned_by_hand() -> None:
    """Every asset carries the release version, so an upgrade reaches the browser.

    The explorer scripts come from the metaseed package and were pinned as
    ?v=3 and ?v=4 by hand; metaseed 0.62.0 changed them and a cached browser
    would have kept drawing the old comparison.
    """
    templates = Path(__file__).resolve().parent.parent / "src" / "metaseed_hub" / "ui" / "templates"
    pinned = [
        f"{page.relative_to(templates)}: {match.group(0)}"
        for page in templates.rglob("*.html")
        for match in re.finditer(r"\.(?:js|css)\?v=\d+", page.read_text(encoding="utf-8"))
    ]
    assert not pinned, pinned


def test_the_deployment_names_the_claim_that_keys_accounts() -> None:
    """Switching to SURFconext changes the identifying claim; it must be a
    deployment setting, or the move needs a code change on the day.
    docs/administration.md, *Sign-in provider*."""
    import yaml

    root = Path(__file__).resolve().parents[1]
    env = (root / "ansible/roles/metaseed-hub/templates/env.j2").read_text()
    group_vars = yaml.safe_load((root / "ansible/group_vars/all.yml").read_text())

    assert "OIDC_USER_ID_CLAIM={{ oidc_user_id_claim }}" in env
    assert group_vars["oidc_user_id_claim"] in {"sub", "voperson_id"}


def test_the_deployment_names_the_publisher_of_public_records() -> None:
    """Public release records name the operator; docs/administration.md, *Public records*."""
    import yaml

    root = Path(__file__).resolve().parents[1]
    env = (root / "ansible/roles/metaseed-hub/templates/env.j2").read_text()
    group_vars = yaml.safe_load((root / "ansible/group_vars/all.yml").read_text())

    for setting in ("publisher_name", "publisher_url", "contact_email"):
        assert f"{setting.upper()}={{{{ {setting} }}}}" in env
        assert setting in group_vars
