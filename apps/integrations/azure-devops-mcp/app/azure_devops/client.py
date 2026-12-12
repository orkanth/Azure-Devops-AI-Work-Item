import base64

import httpx

from app.auth.config import get_azure_devops_settings


class AzureDevOpsClient:
    def __init__(self):
        settings = get_azure_devops_settings()

        credentials = f":{settings.pat.get_secret_value()}".encode()
        encoded_credentials = base64.b64encode(credentials).decode()

        self.client = httpx.AsyncClient(
            base_url=settings.base_url,
            headers={
                "Authorization": f"Basic {encoded_credentials}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            timeout=30.0,
        )

    async def get(self, path: str, params: dict | None = None) -> dict:
        response = await self.client.get(path, params=params)
        response.raise_for_status()
        return response.json()

    async def post(
        self,
        path: str,
        json: dict,
        params: dict | None = None,
    ) -> dict:
        response = await self.client.post(
            path,
            json=json,
            params=params,
        )
        response.raise_for_status()
        return response.json()

    async def patch(
        self,
        path: str,
        json: list,
        params: dict | None = None,
    ) -> dict:
        response = await self.client.patch(
            path,
            json=json,
            params=params,
            headers={
                "Content-Type": "application/json-patch+json",
            },
        )
        response.raise_for_status()
        return response.json()

    async def post_json_patch(
        self,
        path: str,
        json: list,
        params: dict | None = None,
    ) -> dict:
        response = await self.client.post(
            path,
            json=json,
            params=params,
            headers={
                "Content-Type": "application/json-patch+json",
            },
        )
        response.raise_for_status()
        return response.json()

    async def delete(
        self,
        path: str,
        params: dict | None = None,
    ) -> dict:
        response = await self.client.delete(
            path,
            params=params,
        )
        response.raise_for_status()

        return {"status_code": response.status_code}

    async def close(self):
        await self.client.aclose()
