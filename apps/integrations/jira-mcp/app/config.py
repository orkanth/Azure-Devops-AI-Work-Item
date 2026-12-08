from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve the monorepo root .env file.
ROOT_ENV = Path(__file__).resolve().parents[4] / ".env"


class JiraSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_ENV,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    jira_base_url: str = Field(validation_alias="JIRA_BASE_URL")
    jira_email: str = Field(validation_alias="JIRA_EMAIL")
    jira_api_token: str = Field(validation_alias="JIRA_API_TOKEN")
    jira_project_key: str = Field(
        default="KAN",
        validation_alias="JIRA_PROJECT_KEY",
    )


@lru_cache
def get_jira_settings() -> JiraSettings:
    settings = JiraSettings()
    settings.jira_base_url = settings.jira_base_url.rstrip("/")
    return settings
