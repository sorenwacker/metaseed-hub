"""Application configuration using Pydantic Settings."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

# Insecure development fallback for ``secret_key``, which encrypts the session
# cookie. It is public, so outside debug mode the hub refuses to start with it
# (``startup_refusals``); in debug mode the admin dashboard warns.
DEFAULT_SECRET_KEY = "metaseed-hub-dev-secret-key"

# Development OIDC fallbacks, applied only in the ``effective_*`` properties and
# only when neither OIDC_* nor legacy KEYCLOAK_* variables are configured. They
# must not be field defaults: a non-empty ``oidc_*`` default would shadow the
# legacy KEYCLOAK_* configuration, silently authenticating such deployments
# against the localhost development issuer.
DEV_OIDC_ISSUER = "http://localhost:7080/realms/metaseed"
DEV_OIDC_CLIENT_ID = "metaseed-hub"
DEV_OIDC_CLIENT_SECRET = "metaseed-hub-dev-secret"


#: Where the hub is mounted on its host. Templates put it in front of every
#: route; it is not the instance's origin (``Settings.app_url``).
MOUNT_PREFIX = "/hub"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    #: Whether the inline tables offer block selection, fill and paste.
    #: OFF by default: the selection gesture does not work in the browser yet,
    #: and a control that does nothing is worse than an absent one. Set
    #: MULTI_CELL_EDITING=true to work on it in a deployment.

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Database
    database_url: str = "postgresql+asyncpg://metaseed:metaseed_dev@localhost:7432/metaseed_hub"

    # OIDC (supports Keycloak, SRAM, or any OIDC provider). Empty by default so
    # the legacy KEYCLOAK_* variables below can take effect; the effective_*
    # properties fall back to the development defaults when neither is set.
    oidc_issuer: str = ""
    oidc_client_id: str = ""
    oidc_client_secret: str = ""
    oidc_scope: str = "openid email profile"
    #: The claim that identifies a person, and so keys their account. ``sub`` for
    #: Keycloak and SRAM's eduTEAMS proxy; ``voperson_id`` behind SURFconext
    #: EngineBlock, whose ``sub`` is a different value. See
    #: docs/administration.md, *Sign-in provider*.
    oidc_user_id_claim: str = "sub"

    # Legacy Keycloak settings (for backwards compatibility)
    keycloak_url: str = ""
    keycloak_realm: str = ""
    keycloak_client_id: str = ""
    keycloak_client_secret: str = ""

    # Redis
    redis_url: str = "redis://localhost:7379/0"

    # Application
    debug: bool = False
    cors_origins: list[str] = ["http://localhost:7300"]
    app_url: str = "http://localhost:7001"

    # Matomo analytics. Cookieless and first-party, served same-origin at
    # matomo_url so the strict CSP (script-src/connect-src 'self') allows it.
    # Rendered only when matomo_site_id is set, so dev and CI stay clean.
    matomo_url: str = "/matomo/"
    matomo_site_id: str = ""

    # Application secret key, provided by the deployment environment. It
    # encrypts the session cookie, which carries the person's identity and
    # groups, and the stored SEEK keys. See docs/administration.md.
    secret_key: str = DEFAULT_SECRET_KEY

    # Admin access: the full URN of the admin group. A bare name matches that
    # group in every collaboration and is accepted in debug mode only.
    admin_role: str = "admin"

    # How long a user's recorded SRAM group membership stays trusted after the
    # sign-in that recorded it. Older snapshots grant nothing and list nobody,
    # so someone who left a collaboration stops reaching its items through an
    # access token without anyone acting.
    membership_max_age_days: int = 30

    # The organisation that runs the hub, named as publisher and contact point
    # of every public release record and of the catalogue. A setting left empty
    # is left out of the records. CONTACT_EMAIL is a role address, never a
    # person's own. See docs/administration.md, *Public records*.
    publisher_name: str = ""
    publisher_url: str = ""
    contact_email: str = ""

    # SRAM application tokens: members create them in SRAM for this
    # application, and the hub checks each against SRAM's introspection
    # endpoint with this credential (the application's introspection token).
    # Empty, and SRAM tokens are refused as not enabled; hub personal access
    # tokens remain the non-interactive credential, as on a local instance.
    sram_introspection_token: str = ""
    sram_introspection_url: str = "https://sram.surf.nl/api/tokens/introspect"
    # How long an answer is reused before SRAM is asked again. A token SRAM
    # has just revoked keeps working for at most this long.
    sram_introspection_cache_seconds: int = 300

    @property
    def using_default_secret_key(self) -> bool:
        """Return True when the insecure development secret key is still in use."""
        return self.secret_key == DEFAULT_SECRET_KEY

    @property
    def effective_issuer(self) -> str:
        """Return the OIDC issuer URL.

        Precedence: OIDC_ISSUER, then legacy KEYCLOAK_URL/KEYCLOAK_REALM, then
        the development default.
        """
        if self.oidc_issuer:
            return self.oidc_issuer
        if self.keycloak_url and self.keycloak_realm:
            return f"{self.keycloak_url}/realms/{self.keycloak_realm}"
        return DEV_OIDC_ISSUER

    @property
    def effective_client_id(self) -> str:
        """Return the OIDC client ID (same precedence as effective_issuer)."""
        return self.oidc_client_id or self.keycloak_client_id or DEV_OIDC_CLIENT_ID

    @property
    def effective_client_secret(self) -> str:
        """Return the OIDC client secret (same precedence as effective_issuer)."""
        return self.oidc_client_secret or self.keycloak_client_secret or DEV_OIDC_CLIENT_SECRET

    @property
    def oidc_discovery_url(self) -> str:
        """Return the OIDC discovery URL."""
        return f"{self.effective_issuer}/.well-known/openid-configuration"


def startup_refusals(settings: Settings) -> list[str]:
    """Why these settings must not serve a deployment, if they must not.

    Each development default here is public or permissive, so outside debug
    mode the application refuses to start with any of them
    (docs/administration.md, *Security warnings*).

    Args:
        settings: The settings the application would run with.

    Returns:
        One reason per unsafe setting; empty in debug mode or when none is.
    """
    if settings.debug:
        return []
    refusals = []
    if settings.using_default_secret_key:
        refusals.append(
            "SECRET_KEY is the built-in development value, with which anyone can "
            "create a session; set it (openssl rand -base64 48)"
        )
    if settings.effective_issuer == DEV_OIDC_ISSUER:
        refusals.append(
            "no sign-in provider is configured (OIDC_ISSUER), so sign-in would "
            f"use the development issuer {DEV_OIDC_ISSUER}"
        )
    if ":" not in settings.admin_role:
        refusals.append(
            f"ADMIN_ROLE {settings.admin_role!r} is not a full group URN, so it "
            "matches that group in every collaboration"
        )
    return refusals


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
