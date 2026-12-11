from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlparse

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
        configured_org = self.organization.strip().rstrip("/")

        if configured_org.startswith(("http://", "https://")):
            parsed = urlparse(configured_org)

            if parsed.hostname != "dev.azure.com":
                raise ValueError("Invalid Azure DevOps organization URL.")

            organization = unquote(parsed.path.strip("/").split("/")[0])

            if not organization:
                raise ValueError("Azure DevOps organization is missing.")
        else:
            organization = unquote(configured_org)

        return f"https://dev.azure.com/{organization}/{self.project}"


@lru_cache
def get_azure_devops_settings() -> AzureDevOpsSettings:
    settings = AzureDevOpsSettings()

    settings.organization = settings.organization.strip()
    settings.project = settings.project.strip()

    return settings
