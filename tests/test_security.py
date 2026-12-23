"""Security tests for metaseed_hub.ui.

Tests for:
- CSRF validation on POST/PUT/DELETE endpoints
- Authorization enforcement
- XSS prevention
"""

from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException

from metaseed_hub.ui.security import (
    CSRFValidationError,
    csrf_error_response,
    validate_csrf_or_error,
)


def _signed_csrf_token() -> str:
    """Mint a signed CSRF token as the application issues it."""
    from metaseed_hub.ui.helpers import get_or_create_csrf_token

    request = Mock()
    request.cookies = {}
    return get_or_create_csrf_token(request)


class TestCSRFValidation:
    """Tests for CSRF validation functions."""

    def test_validate_csrf_or_error_valid(self) -> None:
        """Does not raise when token is valid."""
        valid_token = _signed_csrf_token()
        request = Mock()
        request.cookies = {"metaseed_csrf_token": valid_token}
        request.headers = {"X-CSRF-Token": valid_token}

        # Should not raise
        validate_csrf_or_error(request)

    def test_validate_csrf_or_error_invalid(self) -> None:
        """Raises CSRFValidationError when token is invalid."""
        request = Mock()
        request.cookies = {"metaseed_csrf_token": "cookie_token"}
        request.headers = {"X-CSRF-Token": "different_token"}

        with pytest.raises(CSRFValidationError):
            validate_csrf_or_error(request)

    def test_validate_csrf_or_error_missing_cookie(self) -> None:
        """Raises CSRFValidationError when cookie is missing."""
        request = Mock()
        request.cookies = {}
        request.headers = {"X-CSRF-Token": "some_token"}

        with pytest.raises(CSRFValidationError):
            validate_csrf_or_error(request)

    def test_validate_csrf_or_error_missing_header(self) -> None:
        """Raises CSRFValidationError when header is missing."""
        request = Mock()
        request.cookies = {"metaseed_csrf_token": "some_token"}
        request.headers = {}

        with pytest.raises(CSRFValidationError):
            validate_csrf_or_error(request)

    def test_csrf_error_response(self) -> None:
        """Returns proper error response."""
        response = csrf_error_response()

        assert response.status_code == 403
        assert b"CSRF validation failed" in response.body


class TestAuthorizationDependencies:
    """Tests for authorization dependency functions."""

    @pytest.mark.asyncio
    async def test_verify_tenant_access_not_found(self) -> None:
        """Raises 404 when tenant not found."""
        from metaseed_hub.ui.dependencies import verify_tenant_access

        session = AsyncMock()
        result_mock = Mock()
        result_mock.scalar_one_or_none.return_value = None
        session.execute.return_value = result_mock

        user = Mock()
        user.keycloak_id = "user12345678"

        with pytest.raises(HTTPException) as exc_info:
            await verify_tenant_access("nonexistent", session, user)

        assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_verify_tenant_access_denied(self) -> None:
        """Raises 403 when user doesn't belong to tenant."""
        from unittest.mock import patch

        from metaseed_hub.ui.dependencies import verify_tenant_access

        requested_tenant = Mock()
        requested_tenant.id = "tenant-1"
        requested_tenant.slug = "other-user"

        user_tenant = Mock()
        user_tenant.id = "tenant-2"  # Different tenant
        user_tenant.slug = "user1234"

        session = AsyncMock()
        result_mock = Mock()
        result_mock.scalar_one_or_none.return_value = requested_tenant
        session.execute.return_value = result_mock

        user = Mock()
        user.keycloak_id = "user12345678"

        with patch(
            "metaseed_hub.access.get_tenant_for_user",
            return_value=user_tenant,
        ):
            with pytest.raises(HTTPException) as exc_info:
                await verify_tenant_access("tenant-1", session, user)

        assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_get_dataset_for_user_not_found(self) -> None:
        """Raises 404 when dataset not found."""
        from metaseed_hub.ui.dependencies import get_dataset_for_user

        session = AsyncMock()
        result_mock = Mock()
        result_mock.scalar_one_or_none.return_value = None
        session.execute.return_value = result_mock

        user = Mock()
        user.keycloak_id = "user12345678"

        with pytest.raises(HTTPException) as exc_info:
            await get_dataset_for_user("nonexistent", session, user)

        assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_require_draft_access_denies_outsider(self) -> None:
        """Raises 403 when the caller can neither own nor access the draft."""
        from unittest.mock import patch

        from metaseed_hub.ui.spec_builder.access import require_draft_access

        draft = Mock()

        session = AsyncMock()
        result_mock = Mock()
        result_mock.scalar_one_or_none.return_value = draft
        session.execute.return_value = result_mock

        with patch(
            "metaseed_hub.ui.spec_builder.access.get_draft_role",
            return_value=None,
        ):
            with pytest.raises(HTTPException) as exc_info:
                await require_draft_access(
                    session, "11111111-1111-1111-1111-111111111111", "outsider-2"
                )

        assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_require_draft_access_allows_member(self) -> None:
        """Returns the draft when the caller may access it."""
        from unittest.mock import patch

        from metaseed_hub.ui.spec_builder.access import require_draft_access

        draft = Mock()

        session = AsyncMock()
        result_mock = Mock()
        result_mock.scalar_one_or_none.return_value = draft
        session.execute.return_value = result_mock

        from metaseed_hub.models import Role

        with patch(
            "metaseed_hub.ui.spec_builder.access.get_draft_role",
            return_value=Role.VIEWER,
        ):
            assert (
                await require_draft_access(
                    session, "11111111-1111-1111-1111-111111111111", "member-2"
                )
                is draft
            )


class TestXSSPrevention:
    """Tests for XSS prevention in templates and handlers."""

    def test_dataset_name_escaped_in_template_context(self) -> None:
        """Dataset names are escaped by Jinja2 autoescaping."""
        # Jinja2 auto-escapes by default
        # This test verifies our understanding
        from jinja2 import Environment, select_autoescape

        env = Environment(autoescape=select_autoescape())
        template = env.from_string("<h1>{{ dataset.name }}</h1>")

        class FakeDataset:
            name = "<script>alert('xss')</script>"

        result = template.render(dataset=FakeDataset())

        assert "&lt;script&gt;" in result
        assert "<script>" not in result

    def test_a_table_row_escapes_cell_values(self) -> None:
        """User-controlled cell values are escaped in a table row, editable or not.

        Every row is rendered from ``partials/record_table_row.html``; the row
        + Add Row returned was built in Python and escaped by hand (#397).
        """
        from jinja2 import Environment, FileSystemLoader

        from metaseed_hub.ui.app import TEMPLATES_DIR

        payload = "<script>alert(1)</script>"
        breakout = '"><img src=x onerror=alert(1)>'
        env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=True)
        html = env.get_template("partials/record_table_row.html").render(
            row={"_idx": 0, "_node_id": "node-1", "editable_col": payload, "parent_col": breakout},
            columns=["editable_col", "parent_col"],
            column_types={},
            kind="entities",
            single=False,
            parent_id_fields={"parent_col": "parent_col"},
            column_allowed={},
            column_suggestions={},
            column_ontologies={},
            reference_fields={},
            nested_entity_type="Sample",
            field_name="samples",
            dataset_id="ds-1",
            node_id="parent-1",
        )

        # No raw tag from the payloads may survive into the markup, and the
        # attribute-breakout quote must be neutralised.
        assert "<script>" not in html
        assert "<img" not in html
        assert '"><img' not in html
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
        assert "&lt;img src=x onerror=alert(1)&gt;" in html


class TestFormProcessing:
    """Tests for form processing utilities."""

    def test_parse_form_field_string(self) -> None:
        """Parses string field correctly."""
        from metaseed_hub.ui.forms import parse_form_field

        assert parse_form_field("hello", "string") == "hello"

    def test_parse_form_field_integer(self) -> None:
        """Parses integer field correctly."""
        from metaseed_hub.ui.forms import parse_form_field

        assert parse_form_field("42", "integer") == 42

    def test_parse_form_field_float(self) -> None:
        """Parses float field correctly."""
        from metaseed_hub.ui.forms import parse_form_field

        assert parse_form_field("3.14", "float") == 3.14

    def test_parse_form_field_boolean_true(self) -> None:
        """Parses boolean true correctly."""
        from metaseed_hub.ui.forms import parse_form_field

        assert parse_form_field("true", "boolean") is True
        assert parse_form_field("1", "boolean") is True
        assert parse_form_field("yes", "boolean") is True

    def test_parse_form_field_boolean_false(self) -> None:
        """Parses boolean false correctly."""
        from metaseed_hub.ui.forms import parse_form_field

        assert parse_form_field("false", "boolean") is False
        assert parse_form_field("0", "boolean") is False

    def test_parse_form_field_empty(self) -> None:
        """Empty string returns None."""
        from metaseed_hub.ui.forms import parse_form_field

        assert parse_form_field("", "string") is None


class TestOAuthScopes:
    """Tests for OAuth scope configuration."""

    @pytest.mark.asyncio
    async def test_login_uses_configured_scope(self) -> None:
        """Login redirect uses configured oidc_scope from settings."""
        from unittest.mock import AsyncMock, patch

        from metaseed_hub.ui.routes.auth import auth_login

        mock_request = Mock()
        mock_request.cookies = {}

        mock_settings = Mock()
        mock_settings.app_url = "https://example.com"
        mock_settings.effective_client_id = "test-client"
        mock_settings.debug = False
        mock_settings.oidc_scope = "openid email profile offline_access eduperson_entitlement"

        mock_oidc_config = {
            "authorization_endpoint": "https://auth.example.com/authorize",
        }

        with (
            patch(
                "metaseed_hub.ui.routes.auth.get_settings",
                return_value=mock_settings,
            ),
            patch(
                "metaseed_hub.ui.routes.auth.get_oidc_config",
                new_callable=AsyncMock,
                return_value=mock_oidc_config,
            ),
        ):
            response = await auth_login(mock_request)

        # Check that the redirect URL contains the configured scope
        redirect_url = response.headers["location"]
        assert "offline_access" in redirect_url
        assert "eduperson_entitlement" in redirect_url
        assert "scope=" in redirect_url


class TestSpecExportAuth:
    """The specification download, metaseed's editor's route on the hub's draft (#395)."""

    async def test_export_refuses_the_session_rather_than_saving_a_401(
        self, session, app_db
    ) -> None:
        """A download that meets an expired session must end on the sign-in
        page, not save the refusal body as a .yaml file. The store raises the
        one session error and the application-wide handler redirects."""
        from fastapi.testclient import TestClient
        from metaseed.specs.schema import ProfileSpec

        from metaseed_hub.main import create_app
        from tests.signed_in import owned_draft

        draft_id, _sub = await owned_draft(session, ProfileSpec(name="test-export", version="1.0"))

        response = TestClient(create_app()).get(
            f"/hub/spec-builder/{draft_id}/export", follow_redirects=False
        )

        assert response.status_code in (302, 303)
        assert "/auth/login" in response.headers["location"]

    async def test_export_returns_yaml_when_authenticated(self, session, app_db) -> None:
        """Export endpoint returns YAML file when authenticated."""
        from metaseed.specs.schema import ProfileSpec

        from tests.signed_in import owned_draft, signed_in

        draft_id, sub = await owned_draft(session, ProfileSpec(name="test-export", version="1.0"))

        with signed_in(sub) as client:
            response = client.get(f"/hub/spec-builder/{draft_id}/export")

        assert response.status_code == 200
        assert 'filename="test-export.yaml"' in response.headers["content-disposition"]
        assert "name: test-export" in response.text
