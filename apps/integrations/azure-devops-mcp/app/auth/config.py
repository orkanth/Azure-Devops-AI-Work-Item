from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV = Path(__file__).resolve().parents[5] / ".env"


class AzureDevOpsSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_ENV,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    organization: str = Field(validation_alias="AZURE_DEVOPS_ORG")
    project: str = Field(validation_alias="AZURE_DEVOPS_PROJECT")
    pat: SecretStr = Field(validation_alias="AZURE_DEVOPS_PAT")

    @property
    def base_url(self) -> str:
        return f"https://dev.azure.com/{self.organization}"


@lru_cache
def get_azure_devops_settings() -> AzureDevOpsSettings:
    settings = AzureDevOpsSettings()

    settings.organization = settings.organization.strip()
    settings.project = settings.project.strip()

    return settings
