# Jira Cloud FastMCP Server

FastMCP integration for Jira Cloud REST APIs.

## Responsibilities

- Authenticate with Jira Cloud using Atlassian email and API token.
- Retrieve Jira projects and project metadata.
- Search and retrieve Jira work items.
- Create and update Jira work items.
- Manage work-item relationships and assignments.
- Validate project permissions and user identities.

## Architecture

- Authentication: Jira Cloud API token.
- HTTP client: httpx.
- Tool framework: FastMCP.
- Validation: Pydantic.

## Security

- Load credentials from environment variables or a secret manager.
- Never expose API tokens in logs or tool responses.
- Validate project scope and user permissions.
- Require explicit confirmation for destructive operations.

## Development

Start with read-only tools and authentication tests.
Introduce write operations after validating API permissions and input schemas.