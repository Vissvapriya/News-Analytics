from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
    PYDANTIC_SETTINGS_AVAILABLE = True
except Exception:
    # Provide lightweight fallbacks when pydantic-settings is not available.
    # These simple classes read from environment variables and keep
    # the application importable for local development without the
    # full dependency.
    import os

    PYDANTIC_SETTINGS_AVAILABLE = False

    class BaseSettings:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)

    class SettingsConfigDict(dict):
        pass

    def _env(name: str, default=None, cast=None):
        v = os.environ.get(name, default)
        if v is None:
            return None
        if cast:
            try:
                return cast(v)
            except Exception:
                return v
        return v

# Always resolve .env from the project root (this file's parent directory)
_ENV_FILE = str(Path(__file__).parent / ".env")


if PYDANTIC_SETTINGS_AVAILABLE:
    class DatabaseSettings(BaseSettings):
        host    : str = Field("localhost", alias="DB_HOST")
        port    : int = Field(5432,        alias="DB_PORT")
        name    : str = Field(...,         alias="DB_NAME")
        user    : str = Field(...,         alias="DB_USER")
        password: str = Field(...,         alias="DB_PASSWORD")

        @property
        def url(self) -> str:
            return (
                f"postgresql+psycopg2://{self.user}:{self.password}"
                f"@{self.host}:{self.port}/{self.name}"
            )

        model_config = SettingsConfigDict(env_file=_ENV_FILE, extra="ignore")
else:
    class DatabaseSettings(BaseSettings):
        host    : str = Field("localhost", alias="DB_HOST")
        port    : int = Field(5432,        alias="DB_PORT")
        name    : str = Field(...,         alias="DB_NAME")
        user    : str = Field(...,         alias="DB_USER")
        password: str = Field(...,         alias="DB_PASSWORD")

        @property
        def url(self) -> str:
            return (
                f"postgresql+psycopg2://{self.user}:{self.password}"
                f"@{self.host}:{self.port}/{self.name}"
            )

        model_config = SettingsConfigDict(env_file=_ENV_FILE, extra="ignore")

        def __init__(self, **kwargs):
            for attr in ("host", "port", "name", "user", "password"):
                if attr in kwargs:
                    setattr(self, attr, kwargs[attr])
            import os

            if not hasattr(self, "host"):
                self.host = os.environ.get("DB_HOST", "localhost")
            if not hasattr(self, "port"):
                try:
                    self.port = int(os.environ.get("DB_PORT", "5432"))
                except Exception:
                    self.port = 5432
            if not hasattr(self, "name"):
                self.name = os.environ.get("DB_NAME")
            if not hasattr(self, "user"):
                self.user = os.environ.get("DB_USER")
            if not hasattr(self, "password"):
                self.password = os.environ.get("DB_PASSWORD")


if PYDANTIC_SETTINGS_AVAILABLE:
    class APISettings(BaseSettings):
        newsapi_key : str = Field("", alias="NEWSAPI_KEY")
        gnews_key   : str = Field("", alias="GNEWS_API_KEY")
        newsdata_key: str = Field("", alias="NEWSDATA_API_KEY")
        openai_key  : str = Field("", alias="OPENAI_API_KEY")
        gemini_key  : str = Field("", alias="GEMINI_API_KEY")

        model_config = SettingsConfigDict(env_file=_ENV_FILE, extra="ignore")
else:
    class APISettings(BaseSettings):
        newsapi_key : str = Field("", alias="NEWSAPI_KEY")
        gnews_key   : str = Field("", alias="GNEWS_API_KEY")
        newsdata_key: str = Field("", alias="NEWSDATA_API_KEY")
        openai_key  : str = Field("", alias="OPENAI_API_KEY")
        gemini_key  : str = Field("", alias="GEMINI_API_KEY")

        model_config = SettingsConfigDict(env_file=_ENV_FILE, extra="ignore")

        def __init__(self, **kwargs):
            for attr in ("newsapi_key", "gnews_key", "newsdata_key", "openai_key", "gemini_key"):
                if attr in kwargs:
                    setattr(self, attr, kwargs[attr])
            import os
            if not hasattr(self, "newsapi_key"):
                self.newsapi_key = os.environ.get("NEWSAPI_KEY", "")
            if not hasattr(self, "gnews_key"):
                self.gnews_key = os.environ.get("GNEWS_API_KEY", "")
            if not hasattr(self, "newsdata_key"):
                self.newsdata_key = os.environ.get("NEWSDATA_API_KEY", "")
            if not hasattr(self, "openai_key"):
                self.openai_key = os.environ.get("OPENAI_API_KEY", "")
            if not hasattr(self, "gemini_key"):
                self.gemini_key = os.environ.get("GEMINI_API_KEY", "")


if PYDANTIC_SETTINGS_AVAILABLE:
    class AppSettings(BaseSettings):
        env      : str = Field("development", alias="APP_ENV")
        log_level: str = Field("INFO",        alias="LOG_LEVEL")

        model_config = SettingsConfigDict(env_file=_ENV_FILE, extra="ignore")
else:
    class AppSettings(BaseSettings):
        env      : str = Field("development", alias="APP_ENV")
        log_level: str = Field("INFO",        alias="LOG_LEVEL")

        model_config = SettingsConfigDict(env_file=_ENV_FILE, extra="ignore")

        def __init__(self, **kwargs):
            for attr in ("env", "log_level"):
                if attr in kwargs:
                    setattr(self, attr, kwargs[attr])
            import os
            if not hasattr(self, "env"):
                self.env = os.environ.get("APP_ENV", "development")
            if not hasattr(self, "log_level"):
                self.log_level = os.environ.get("LOG_LEVEL", "INFO")


@lru_cache(maxsize=1)
def get_db_settings() -> DatabaseSettings:
    return DatabaseSettings()


@lru_cache(maxsize=1)
def get_api_settings() -> APISettings:
    return APISettings()


@lru_cache(maxsize=1)
def get_app_settings() -> AppSettings:
    return AppSettings()
