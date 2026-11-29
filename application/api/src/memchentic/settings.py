"""Application settings loaded from the environment."""

import logging
import ssl
from functools import lru_cache
from typing import Literal
from urllib.parse import quote, urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

OAuthProvider = Literal[
    "google",
    "github",
    "okta",
    "authentik",
    "keycloak",
    "auth0",
    "entra",
    "gitlab",
    "generic",
    "internal",
]

PostgresSslMode = Literal["disable", "prefer", "require", "verify-ca", "verify-full"]


class Settings(BaseSettings):
    """Application settings read from environment variables and ``.env``."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    base_url: str = Field(default="http://localhost:8080", alias="BASE_URL")
    oauth_provider: OAuthProvider = Field(default="internal", alias="OAUTH_PROVIDER")
    oauth_client_id: str = Field(default="", alias="OAUTH_CLIENT_ID")
    oauth_client_secret: str = Field(default="", alias="OAUTH_CLIENT_SECRET")
    oauth_issuer: str = Field(default="", alias="OAUTH_ISSUER")
    oauth_audience: str = Field(default="", alias="OAUTH_AUDIENCE")
    oauth_jwks_uri: str = Field(default="", alias="OAUTH_JWKS_URI")
    # Blank means "use the provider preset's default scopes" (see resolve_scopes).
    oauth_scopes: str = Field(default="", alias="OAUTH_SCOPES")
    # Comma-separated private-use URI schemes (RFC 8252 section 7.1) that
    # /oauth/register accepts as redirect URIs for native clients.
    oauth_native_redirect_schemes: str = Field(
        default="cursor", alias="OAUTH_NATIVE_REDIRECT_SCHEMES"
    )

    admin_display_name: str = Field(default="Admin", alias="ADMIN_DISPLAY_NAME")
    admin_email: str = Field(default="admin@example.com", alias="ADMIN_EMAIL")
    admin_password: str = Field(default="change-me", alias="ADMIN_PASSWORD")
    admin_api_key: str = Field(default="change-me-admin-api-key", alias="ADMIN_API_KEY")

    postgres_user: str = Field(default="memchentic", alias="POSTGRES_USER")
    postgres_password: str = Field(default="memchentic", alias="POSTGRES_PASSWORD")
    # Runtime role (NOSUPERUSER, NOBYPASSRLS). Migrations use POSTGRES_USER.
    postgres_app_user: str = Field(default="memchentic_app", alias="POSTGRES_APP_USER")
    postgres_app_password: str = Field(default="", alias="POSTGRES_APP_PASSWORD")
    postgres_hostname: str = Field(default="postgres", alias="POSTGRES_HOSTNAME")
    postgres_port: int = Field(default=5432, ge=1, le=65535, alias="POSTGRES_PORT")
    postgres_db: str = Field(default="memchentic", alias="POSTGRES_DB")
    postgres_sslmode: PostgresSslMode = Field(default="prefer", alias="POSTGRES_SSLMODE")
    postgres_sslrootcert: str = Field(default="", alias="POSTGRES_SSLROOTCERT")
    # SQLAlchemy pool per app process. Formula for operators:
    # replicas x (db_pool_size + db_max_overflow + 1 LISTEN) < postgres max_connections.
    db_pool_size: int = Field(default=5, ge=1, alias="DB_POOL_SIZE")
    db_max_overflow: int = Field(default=10, ge=0, alias="DB_MAX_OVERFLOW")
    db_pool_timeout: float = Field(default=30.0, gt=0, alias="DB_POOL_TIMEOUT")
    # False when a separate one-shot process (python -m memchentic.migrate)
    # applies migrations; the application then needs no owner-role password.
    run_migrations_on_boot: bool = Field(default=True, alias="RUN_MIGRATIONS_ON_BOOT")

    # Encrypts secrets the app itself stores in Postgres (internal JWT signing keys).
    # Changing it makes existing signing keys unreadable; rotate by re-keying the rows.
    encryption_key: str = Field(default="", alias="ENCRYPTION_KEY")

    near_dup_threshold: float = Field(default=0.92, alias="NEAR_DUP_THRESHOLD")
    rrf_k: int = Field(default=60, alias="RRF_K")
    near_dup_candidates: int = Field(default=5, ge=1, alias="NEAR_DUP_CANDIDATES")
    overlap_scan_limit: int = Field(default=2000, ge=1, alias="OVERLAP_SCAN_LIMIT")
    search_recency_half_life_days: float = Field(
        default=30.0, gt=0, alias="SEARCH_RECENCY_HALF_LIFE_DAYS"
    )
    search_path_boost: float = Field(default=0.15, ge=0, alias="SEARCH_PATH_BOOST")
    # Relevance floor for the vector leg of hybrid search. A memory that is not
    # a keyword match is returned only when its cosine similarity to the query
    # is at least this value. -1 turns the floor off.
    search_min_similarity: float = Field(
        default=0.2, ge=-1.0, le=1.0, alias="SEARCH_MIN_SIMILARITY"
    )
    # Recency is a bounded boost: a just-written memory scores at most
    # (1 + SEARCH_RECENCY_WEIGHT) times an old one of equal relevance.
    search_recency_weight: float = Field(default=0.25, ge=0, le=1.0, alias="SEARCH_RECENCY_WEIGHT")

    # Sliding TTL: 0 disables the default / ceiling respectively.
    memory_default_ttl_days: int = Field(default=90, ge=0, alias="MEMORY_DEFAULT_TTL_DAYS")
    memory_ttl_extend_days: int = Field(default=90, ge=0, alias="MEMORY_TTL_EXTEND_DAYS")
    memory_ttl_touch_debounce_hours: float = Field(
        default=6.0, ge=0, alias="MEMORY_TTL_TOUCH_DEBOUNCE_HOURS"
    )
    memory_max_ttl_days: int = Field(default=730, ge=0, alias="MEMORY_MAX_TTL_DAYS")
    memory_usage_score_weight: float = Field(default=0.05, ge=0, alias="MEMORY_USAGE_SCORE_WEIGHT")
    # Minutes of MCP activity without a write before tool results carry a
    # capture nudge. 0 disables the nudge.
    memory_nudge_capture_minutes: int = Field(
        default=20, ge=0, alias="MEMORY_NUDGE_CAPTURE_MINUTES"
    )
    search_usage_decay_weight: float = Field(
        default=0.15, ge=0, le=1.0, alias="SEARCH_USAGE_DECAY_WEIGHT"
    )
    search_usage_decay_half_life_days: float = Field(
        default=30.0, gt=0, alias="SEARCH_USAGE_DECAY_HALF_LIFE_DAYS"
    )
    # Optional ingest LLM (use_llm). openai = OpenAI-compatible (/chat/completions),
    # including OpenRouter and local gateways. anthropic / google use their APIs.
    memory_llm_provider: Literal["openai", "anthropic", "google"] = Field(
        default="openai", alias="MEMORY_LLM_PROVIDER"
    )
    memory_llm_base_url: str = Field(default="", alias="MEMORY_LLM_BASE_URL")
    memory_llm_api_key: str = Field(default="", alias="MEMORY_LLM_API_KEY")
    memory_llm_model: str = Field(default="gpt-4o-mini", alias="MEMORY_LLM_MODEL")

    def memory_llm_configured(self) -> bool:
        """Return whether the optional memory LLM path can be attempted.

        ``openai`` needs a non-empty base URL (API key optional for some local
        servers). ``anthropic`` and ``google`` need a non-empty API key (public
        API hosts are used when base URL is empty).
        """
        provider = self.memory_llm_provider
        key = self.memory_llm_api_key.strip()
        base = self.memory_llm_base_url.strip()
        if provider == "openai":
            return bool(base)
        if provider in ("anthropic", "google"):
            return bool(key)
        return False

    # Optional System One decision gate (Jev hosted / Kev self-hosted).
    # Empty base URL disables the path. Same API for both products.
    memory_decision_base_url: str = Field(default="", alias="MEMORY_DECISION_BASE_URL")
    memory_decision_api_key: str = Field(default="", alias="MEMORY_DECISION_API_KEY")
    memory_decision_model: str = Field(default="kev-latest", alias="MEMORY_DECISION_MODEL")

    def memory_decision_configured(self) -> bool:
        """Return whether the optional System One decision gate can be attempted."""
        return bool(self.memory_decision_base_url.strip())

    # Default result counts when callers omit ``limit`` (MCP/REST/services).
    search_default_limit: int = Field(default=20, ge=1, alias="SEARCH_DEFAULT_LIMIT")
    browse_default_limit: int = Field(default=50, ge=1, alias="BROWSE_DEFAULT_LIMIT")
    result_max_limit: int = Field(default=100, ge=1, alias="RESULT_MAX_LIMIT")

    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173", alias="CORS_ORIGINS"
    )
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    session_remember_days: int = Field(default=30, ge=1, alias="SESSION_REMEMBER_DAYS")
    session_browser_hours: int = Field(default=12, ge=1, alias="SESSION_BROWSER_HOURS")
    session_cookie_secure: bool | None = Field(default=None, alias="SESSION_COOKIE_SECURE")
    register_enabled: bool = Field(default=True, alias="REGISTER_ENABLED")
    enable_api_docs: bool = Field(default=False, alias="ENABLE_API_DOCS")
    allow_hash_embeddings: bool = Field(default=False, alias="ALLOW_HASH_EMBEDDINGS")

    # Outbound mail. Empty SMTP_HOST (or SMTP_FROM) means mail is disabled.
    # First-boot values only; afterwards System Settings owns the rows.
    smtp_host: str = Field(default="", alias="SMTP_HOST")
    smtp_port: int = Field(default=587, ge=1, le=65535, alias="SMTP_PORT")
    smtp_username: str = Field(default="", alias="SMTP_USERNAME")
    smtp_password: str = Field(default="", alias="SMTP_PASSWORD")
    smtp_from: str = Field(default="", alias="SMTP_FROM")
    smtp_use_tls: bool = Field(default=True, alias="SMTP_USE_TLS")

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        """Accept any letter case for ``LOG_LEVEL``; reject unknown names at load.

        A blank value means the default (Compose often ships ``KEY=``).
        """
        name = "" if value is None else str(value).strip().upper()
        if not name:
            return "INFO"
        valid = logging.getLevelNamesMapping()
        if name not in valid:
            raise ValueError(f"LOG_LEVEL must be one of {', '.join(sorted(valid))}; got {value!r}")
        return name

    @field_validator("session_cookie_secure", mode="before")
    @classmethod
    def _empty_optional_bool(cls, value: object) -> object:
        """Treat blank env values as unset (Compose often ships ``KEY=``)."""
        if value is None or value == "":
            return None
        return value

    @property
    def admin_contact_email(self) -> str:
        """Canonical email on the ``ADMIN_EMAIL`` administrator (login identity).

        ``ADMIN_EMAIL`` is required in real deployments. Empty values fall back
        to ``admin@example.com`` so local placeholders still boot.
        """
        email = self.admin_email.strip()
        return email or "admin@example.com"

    @property
    def postgres_ssl(self) -> str | ssl.SSLContext:
        """Return the asyncpg ``ssl`` argument for ``POSTGRES_SSLMODE``.

        ``verify-ca`` / ``verify-full`` build a context trusting
        ``POSTGRES_SSLROOTCERT`` (system CAs when empty); ``verify-full`` also
        checks the server hostname. Other modes pass through as libpq names.
        """
        mode = self.postgres_sslmode
        if mode not in ("verify-ca", "verify-full"):
            return mode
        ctx = ssl.create_default_context(cafile=self.postgres_sslrootcert.strip() or None)
        ctx.check_hostname = mode == "verify-full"
        return ctx

    @property
    def migration_database_url(self) -> str:
        """Owner/superuser DSN for Alembic (table owner; can CREATE ROLE)."""
        return self._dsn(user=self.postgres_user, password=self.postgres_password)

    @property
    def database_url(self) -> str:
        """Runtime DSN as the non-superuser app role (RLS enforced).

        Raises:
            RuntimeError: ``POSTGRES_APP_PASSWORD`` is empty. The owner role
                bypasses RLS, so there is no fallback to the owner URL.
        """
        app_user = self.postgres_app_user.strip() or "memchentic_app"
        app_password = self.postgres_app_password
        if not app_password:
            raise RuntimeError(
                "POSTGRES_APP_PASSWORD is empty; refusing to use the owner role at runtime"
            )
        return self._dsn(user=app_user, password=app_password)

    @property
    def cookie_secure(self) -> bool:
        """Whether the session cookie carries ``Secure``.

        Explicit ``SESSION_COOKIE_SECURE`` wins. Otherwise Secure is on unless
        the ``BASE_URL`` host is loopback (local http dev).
        """
        if self.session_cookie_secure is not None:
            return self.session_cookie_secure
        host = (urlparse(self.base_url).hostname or "").casefold()
        return host not in {"localhost", "127.0.0.1", "::1"}

    @property
    def cors_origin_list(self) -> list[str]:
        """Return ``CORS_ORIGINS`` as a list."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def mcp_resource_url(self) -> str:
        """Return the public URL of the MCP endpoint."""
        return f"{self.base_url.rstrip('/')}/mcp"

    @property
    def session_issuer(self) -> str:
        """Issuer claim for memchentic-signed GUI/session access tokens.

        Always this instance's ``BASE_URL``, even when ``OAUTH_PROVIDER`` is an
        external IdP (IdP JWTs keep their own issuer via JWKS verification).
        """
        return self.base_url.rstrip("/")

    @property
    def effective_audience(self) -> str:
        """Return ``OAUTH_AUDIENCE``, else the MCP resource URL."""
        return self.oauth_audience or self.mcp_resource_url

    @property
    def web_oauth_enabled(self) -> bool:
        """True when an external IdP client is configured for browser Sign-in."""
        return self.oauth_provider != "internal" and bool(self.oauth_client_id.strip())

    @property
    def web_oauth_redirect_uri(self) -> str:
        """Fixed browser OAuth callback registered on the IdP."""
        return f"{self.base_url.rstrip('/')}/api/auth/oauth/callback"

    def _dsn(self, *, user: str, password: str) -> str:
        host = self.postgres_hostname.strip()
        # ``quote(..., safe="")`` percent-encodes every reserved character and
        # writes a space as ``%20``. Every consumer of this URL decodes with
        # ``unquote`` (SQLAlchemy and the event listener), which reverses
        # ``%20`` but not the ``+`` that ``quote_plus`` would write.
        db = quote(self.postgres_db, safe="")
        return (
            f"postgresql+asyncpg://{quote(user, safe='')}:{quote(password, safe='')}"
            f"@{host}:{self.postgres_port}/{db}"
        )

    def resolve_search_limit(self, limit: int | None) -> int:
        """Clamp a search/find limit, substituting the env default when omitted."""
        raw = self.search_default_limit if limit is None else limit
        return max(1, min(int(raw), self.result_max_limit))

    def resolve_browse_limit(self, limit: int | None) -> int:
        """Clamp a browse/list limit, substituting the env default when omitted."""
        raw = self.browse_default_limit if limit is None else limit
        return max(1, min(int(raw), self.result_max_limit))

    def insecure_secret_problems(self, *, for_migration: bool = False) -> dict[str, str]:
        """Explain which bootstrap secrets are unusable and why.

        Args:
            for_migration: True for the one-shot migration process, which
                always needs the owner-role password.

        Returns:
            Mapping of env var name to a short requirement text, for every
            secret that is empty, a placeholder, or too short. Never contains
            the secret values.
        """
        weak_exact = {"", "change-me", "change-me-admin-api-key", "memchentic"}
        checks: dict[str, tuple[str, int]] = {
            "ADMIN_PASSWORD": (self.admin_password, 16),
            "ADMIN_API_KEY": (self.admin_api_key, 16),
            "ENCRYPTION_KEY": (self.encryption_key, 32),
            "POSTGRES_PASSWORD": (self.postgres_password, 16),
            "POSTGRES_APP_PASSWORD": (self.postgres_app_password, 16),
        }
        # Only the process that migrates needs the owner-role password.
        if not (self.run_migrations_on_boot or for_migration):
            del checks["POSTGRES_PASSWORD"]
        problems: dict[str, str] = {}
        for name, (value, min_len) in checks.items():
            if value == "":
                problems[name] = f"is empty; needs {min_len}+ characters"
            elif value in weak_exact or "change-me" in value.casefold():
                problems[name] = f"is a placeholder; needs a random value of {min_len}+ characters"
            elif len(value) < min_len:
                problems[name] = f"is too short; needs {min_len}+ characters"
        return problems

    def insecure_secret_names(self, *, for_migration: bool = False) -> list[str]:
        """Name bootstrap secrets that are empty, placeholders, or too short.

        Args:
            for_migration: Passed on to ``insecure_secret_problems``.

        Returns:
            Env var names that must be changed before the process may start.
        """
        return list(self.insecure_secret_problems(for_migration=for_migration))


@lru_cache
def get_settings() -> Settings:
    """Return the cached process-wide settings."""
    return Settings()
