"""Core configuration module for NEXORA backend.

Defines operational MySQL (`nexora_db`) vs. test (`TEST_DATABASE_URL`) settings and
provides `require_destructive_mysql_test_url()` so destructive integration tests cannot
run against `nexora_db` unless `NEXORA_ALLOW_DESTRUCTIVE_MYSQL_TESTS=1` is explicitly set.
"""

import os
from pathlib import Path
import re
from typing import Optional, Union
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


class Settings(BaseSettings):
    PROJECT_NAME: str = "NEXORA Retail Management & Intelligence System"
    VERSION: str = "0.1.0"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    @field_validator("DEBUG", mode="before")
    @classmethod
    def parse_debug(cls, v: Union[bool, str, int]) -> bool:
        """Coerce common string values (e.g. 'release', 'prod', 'debug') into a boolean."""
        if isinstance(v, str):
            val = v.strip().lower()
            if val in ("true", "1", "yes", "debug", "dev", "development"):
                return True
            if val in ("false", "0", "no", "release", "prod", "production"):
                return False
        return bool(v)

    # MySQL Database Settings (populated from environment variables; no live connection at import time)
    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_NAME: str = "nexora_db"
    DB_ECHO: bool = False
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_RECYCLE: int = 1800

    # Explicit integration test database URL (never falls back silently to DB_NAME)
    TEST_DATABASE_URL: Optional[str] = None

    # In-process dev outbox worker is strictly disabled by default; production uses CLI worker.
    ENABLE_DEV_OUTBOX_WORKER: bool = False

    # SYS-03 background smart alert monitoring interval (single-process Uvicorn setup).
    ALERT_MONITOR_INTERVAL_SECONDS: int = 120

    def get_database_url(self) -> URL:
        """Build a PyMySQL utf8mb4 connection URL safely without exposing credentials in logs."""
        return URL.create(
            drivername="mysql+pymysql",
            username=self.DB_USER,
            password=self.DB_PASSWORD or None,
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
            query={"charset": "utf8mb4"},
        )

    @property
    def sqlalchemy_database_uri(self) -> str:
        """Render the full SQLAlchemy URI for engine creation or Alembic configuration."""
        return self.get_database_url().render_as_string(hide_password=False)

    def get_test_database_url(self, explicit_url: Optional[str] = None) -> str:
        """Return an explicitly configured test DB URL after verifying it cannot target DB_NAME."""
        raw_url = (explicit_url if explicit_url is not None else self.TEST_DATABASE_URL) or ""
        raw_url = raw_url.strip()
        if not raw_url:
            raise RuntimeError(
                "TEST_DATABASE_URL is not configured; refusing to run MySQL integration tests."
            )

        parsed = make_url(raw_url)
        if parsed.get_backend_name() != "mysql":
            raise ValueError(
                f"Unsafe TEST_DATABASE_URL: MySQL driver required, got '{parsed.drivername}'."
            )

        test_db = (parsed.database or "").strip().lower()
        dev_db = self.DB_NAME.strip().lower()
        if not test_db:
            raise ValueError("TEST_DATABASE_URL must specify a dedicated test database name.")

        tokens = {tok for tok in re.split(r"[^a-z0-9]+", test_db) if tok}
        unsafe_tokens = ("prod", "production", "staging", "stage", "live")
        if any(
            tok in unsafe_tokens
            or re.match(r"^(prod|production|staging|stage|live)\d+$", tok)
            for tok in tokens
        ):
            raise RuntimeError(
                f"Unsafe TEST_DATABASE_URL: production-like database name '{parsed.database}' rejected."
            )

        local_aliases = {"localhost", "127.0.0.1", "::1"}
        test_host = (parsed.host or "").strip().lower()
        dev_host = self.DB_HOST.strip().lower()
        same_host = (
            test_host in local_aliases and dev_host in local_aliases
        ) or (test_host == dev_host)
        test_port = parsed.port or 3306

        if test_db == dev_db or (same_host and test_port == self.DB_PORT and test_db == dev_db):
            raise RuntimeError(
                f"Unsafe TEST_DATABASE_URL: target database '{parsed.database}' matches "
                f"development DB_NAME '{self.DB_NAME}'."
            )

        if "test" not in tokens:
            raise RuntimeError(
                f"Unsafe TEST_DATABASE_URL: database name '{parsed.database}' must contain "
                "'test' as a distinct token."
            )
        return raw_url

    # ML Artifacts path relative to backend root directory (backend/ml/models)
    MODELS_DIR: str = str(Path(__file__).resolve().parent.parent.parent / "ml" / "models")

    # Task 12 Experimental ML Artifacts path relative to backend root directory (backend/ml/models_task12)
    EXPERIMENTAL_MODELS_DIR: str = str(Path(__file__).resolve().parent.parent.parent / "ml" / "models_task12")

    model_config = SettingsConfigDict(
        case_sensitive=True,
        env_file=str(Path(__file__).resolve().parent.parent.parent / ".env"),
        extra="ignore"
    )


settings = Settings()

DESTRUCTIVE_MYSQL_TESTS_ENV_VAR = "NEXORA_ALLOW_DESTRUCTIVE_MYSQL_TESTS"


def require_destructive_mysql_test_url(
    explicit_url: Optional[str] = None,
    *,
    allow_destructive: Optional[str] = None,
    settings_obj: Optional[Settings] = None,
) -> str:
    """Validate explicit destructive-test opt-in and test DB URL before migrations."""
    opt_in = (
        os.getenv(DESTRUCTIVE_MYSQL_TESTS_ENV_VAR)
        if allow_destructive is None
        else allow_destructive
    )
    if opt_in != "1":
        raise RuntimeError(
            f"Destructive MySQL integration tests are disabled by default. "
            f"Set {DESTRUCTIVE_MYSQL_TESTS_ENV_VAR}=1 to explicitly allow "
            f"Alembic downgrade/upgrade against TEST_DATABASE_URL."
        )
    cfg = settings_obj or settings
    return cfg.get_test_database_url(explicit_url)
