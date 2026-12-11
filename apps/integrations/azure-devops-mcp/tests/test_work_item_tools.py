import pytest

from app.tools import work_item_tools
from types import SimpleNamespace


@pytest.mark.asyncio
async def test_get_work_item_success(monkeypatch):
    expected_result = {
        "id": 99,
        "rev": 1,
        "fields": {
            "System.Title": "Protect payslip and payroll result data",
            "System.WorkItemType": "Task",
        },
    }

    class MockAzureDevOpsClient:
        async def get(self, path, params=None):
            assert path == "/_apis/wit/workitems/99"
            assert params["api-version"] == "7.1"
            assert params["$expand"] == "All"
            return expected_result

        async def close(self):
            pass

    monkeypatch.setattr(
        work_item_tools,
        "AzureDevOpsClient",
        MockAzureDevOpsClient,
    )

    result = await work_item_tools.get_work_item(99)

    assert result == expected_result
    assert result["id"] == 99


@pytest.mark.asyncio
@pytest.mark.parametrize("work_item_id", [0, -1, -99])
async def test_get_work_item_rejects_invalid_id(work_item_id):
    with pytest.raises(ValueError):
        await work_item_tools.get_work_item(work_item_id)


@pytest.mark.asyncio
async def test_get_work_item_closes_client_on_api_error(monkeypatch):
    client_closed = False

    class MockAzureDevOpsClient:
        async def get(self, path, params=None):
            raise RuntimeError("Azure DevOps API error")

        async def close(self):
            nonlocal client_closed
            client_closed = True

    monkeypatch.setattr(
        work_item_tools,
        "AzureDevOpsClient",
        MockAzureDevOpsClient,
    )

    with pytest.raises(RuntimeError, match="Azure DevOps API error"):
        await work_item_tools.get_work_item(99)

    assert client_closed is True


@pytest.mark.asyncio
async def test_create_work_item_success(monkeypatch):
    expected_result = {
        "id": 120,
        "url": "https://dev.azure.com/org/project/_apis/wit/workItems/120",
        "fields": {
            "System.Title": "Implement authentication",
            "System.WorkItemType": "User Story",
            "System.State": "New",
        },
    }

    captured_patch = None

    monkeypatch.setattr(
        work_item_tools,
        "get_azure_devops_settings",
        lambda: SimpleNamespace(project="Demo Project"),
    )

    class MockAzureDevOpsClient:
        async def patch(self, path, json, params=None):
            nonlocal captured_patch

            assert path == "/Demo%20Project/_apis/wit/workitems/$User%20Story"
            assert params["api-version"] == "7.1"

            captured_patch = json
            return expected_result

        async def close(self):
            pass

    monkeypatch.setattr(
        work_item_tools,
        "AzureDevOpsClient",
        MockAzureDevOpsClient,
    )

    result = await work_item_tools.create_work_item(
        work_item_type="User Story",
        title="Implement authentication",
        description="Implement secure authentication.",
        assigned_to="developer@example.com",
        area_path="Demo Project\\Development",
        iteration_path="Demo Project\\Sprint 1",
    )

    assert result["success"] is True
    assert result["id"] == 120
    assert result["title"] == "Implement authentication"

    assert any(item["path"] == "/fields/System.Title" for item in captured_patch)
    assert any(item["path"] == "/fields/System.AssignedTo" for item in captured_patch)


@pytest.mark.asyncio
async def test_create_work_item_with_parent(monkeypatch):
    monkeypatch.setattr(
        work_item_tools,
        "get_azure_devops_settings",
        lambda: SimpleNamespace(project="Demo Project"),
    )

    class MockAzureDevOpsClient:
        async def get(self, path, params=None):
            assert path == "/_apis/wit/workitems/99"

            return {
                "id": 99,
                "url": "https://dev.azure.com/org/project/_apis/wit/workItems/99",
            }

        async def patch(self, path, json, params=None):
            parent_relation = next(
                item for item in json if item["path"] == "/relations/-"
            )

            assert parent_relation["value"]["rel"] == (
                "System.LinkTypes.Hierarchy-Reverse"
            )
            assert parent_relation["value"]["url"].endswith("/99")

            return {
                "id": 121,
                "url": "https://dev.azure.com/org/project/_apis/wit/workItems/121",
                "fields": {
                    "System.Title": "Build login screen",
                    "System.WorkItemType": "Task",
                    "System.State": "New",
                },
            }

        async def close(self):
            pass

    monkeypatch.setattr(
        work_item_tools,
        "AzureDevOpsClient",
        MockAzureDevOpsClient,
    )

    result = await work_item_tools.create_work_item(
        work_item_type="Task",
        title="Build login screen",
        parent_work_item_id=99,
    )

    assert result["success"] is True
    assert result["id"] == 121
    assert result["parent_work_item_id"] == 99


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kwargs",
    [
        {"work_item_type": "", "title": "Test"},
        {"work_item_type": "Task", "title": ""},
        {"work_item_type": "Task", "title": "Test", "parent_work_item_id": -1},
        {"work_item_type": "Task$", "title": "Test"},
    ],
)
async def test_create_work_item_rejects_invalid_input(kwargs):
    with pytest.raises(ValueError):
        await work_item_tools.create_work_item(**kwargs)


@pytest.mark.asyncio
async def test_create_work_item_closes_client_on_api_error(monkeypatch):
    client_closed = False

    monkeypatch.setattr(
        work_item_tools,
        "get_azure_devops_settings",
        lambda: SimpleNamespace(project="Demo Project"),
    )

    class MockAzureDevOpsClient:
        async def patch(self, path, json, params=None):
            raise RuntimeError("Azure DevOps API error")

        async def close(self):
            nonlocal client_closed
            client_closed = True

    monkeypatch.setattr(
        work_item_tools,
        "AzureDevOpsClient",
        MockAzureDevOpsClient,
    )

    with pytest.raises(RuntimeError, match="Azure DevOps API error"):
        await work_item_tools.create_work_item(
            work_item_type="Task",
            title="Test task",
        )

    assert client_closed is True
