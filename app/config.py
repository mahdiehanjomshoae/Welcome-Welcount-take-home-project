"""
Settings read from environment variables (or a local .env file), with
sane defaults so the app still runs with zero configuration. Nothing else
in the codebase should read os.environ directly — this is the one place
that knows where configuration comes from.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./welcount.db"
    app_title: str = "Welcount — Newcomer Account"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
