import logging
from typing import Any, Literal
import re
from langchain_core.messages import (
    AnyMessage,
    HumanMessage,
    SystemMessage,
)
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from app.core.config import settings
from app.services.nestjs_client import nestjs_client
from app.agents.jira.prompts import JIRA_SYSTEM_PROMPT

logger = logging.getLogger(__name__)


class JiraRequest(BaseModel):
    """Structured interpretation of a Jira request."""

    intent: Literal[
        "get_current_user",
        "get_project",
        "search_issues",
        "get_issue",
        "create_issue",
        "update_issue",
        "delete_issue",
        "bulk_delete_issues",
        "get_bulk_operation_status",
        "add_comment",
        "get_comments",
        "search_users",
        "other",
    ]

    project_key: str | None = None
    issue_key: str | None = None
    issue_keys: list[str] = Field(default_factory=list)

    summary: str | None = None
    description: str | None = None
    issue_type: str | None = None

    jql: str | None = None
    max_results: int | None = None
    next_page_token: str | None = None

    priority: str | None = None
    status: str | None = None
    labels: list[str] | None = None

    assignee_name: str | None = None
    assignee_email: str | None = None
    assignee_account_id: str | None = None

    comment: str | None = None
    start_at: int | None = None
    task_id: str | None = None


class JiraAgent:

    ALLOWED_TOOLS = {
        "get_current_user": "jira_get_current_user",
        "get_project": "jira_get_project",
        "search_issues": "jira_search_issues",
        "get_issue": "jira_get_issue",
        "create_issue": "jira_create_issue",
        "update_issue": "jira_update_issue",
        "delete_issue": "jira_delete_issue",
        "bulk_delete_issues": "jira_bulk_delete_issues",
        "get_bulk_operation_status": "jira_get_bulk_operation_status",
        "add_comment": "jira_add_comment",
        "get_comments": "jira_get_comments",
        "search_users": "jira_search_users",
    }

    def __init__(self, llm=None):

        self.llm = llm or ChatOpenAI(
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            use_responses_api=True,
        )

        self.request_llm = self.llm.with_structured_output(JiraRequest)

    async def execute(
        self,
        question: str,
        messages: list[AnyMessage] | None = None,
    ) -> dict[str, Any]:

        if not isinstance(question, str) or not question.strip():
            raise ValueError("Question cannot be empty.")

        conversation = [
            message
            for message in (messages or [])
            if isinstance(message, HumanMessage)
            or message.__class__.__name__ == "AIMessage"
        ]

        request = await self.request_llm.ainvoke(
            [
                SystemMessage(content=JIRA_SYSTEM_PROMPT),
                *conversation,
                HumanMessage(content=question.strip()),
            ]
        )

        logger.info("Jira request interpreted: intent=%s", request.intent)

        if request.intent == "other":
            return self._clarification(
                "I couldn't identify the Jira operation. Could you clarify?"
            )

        return await self._execute_request(request)

    async def _execute_request(
        self,
        request: JiraRequest,
    ) -> dict[str, Any]:

        intent = request.intent

        if intent == "get_current_user":
            return await self._call("jira_get_current_user", {})

        if intent == "get_project":
            if not request.project_key:
                return self._clarification("Which Jira project key should I retrieve?")

            return await self._call(
                "jira_get_project",
                {"project_key": request.project_key.strip().upper()},
            )

        if intent == "search_issues":
            if not request.jql:
                return self._clarification(
                    "Please specify which Jira issues you want to find."
                )

            return await self._call(
                "jira_search_issues",
                {
                    "jql": request.jql,
                    "max_results": request.max_results or 20,
                    "next_page_token": request.next_page_token,
                },
            )

        if intent == "get_issue":
            if not request.issue_key:
                return self._clarification("Which Jira issue key should I retrieve?")

            return await self._call(
                "jira_get_issue",
                {"issue_key": request.issue_key.strip().upper()},
            )

        if intent == "create_issue":
            if not request.project_key or not request.summary:
                return self._clarification(
                    "Please provide the Jira project key and issue summary."
                )

            return await self._call(
                "jira_create_issue",
                {
                    "project_key": request.project_key.strip().upper(),
                    "summary": request.summary.strip(),
                    "issue_type": request.issue_type or "Task",
                    "description": request.description,
                },
            )

        if intent == "update_issue":
            if not request.issue_key:
                return self._clarification("Which Jira issue should I update?")

            updates = {
                "summary": request.summary,
                "description": request.description,
                "priority": request.priority,
                "assignee_account_id": request.assignee_account_id,
                "labels": request.labels,
                "status": request.status,
            }

            updates = {
                key: value for key, value in updates.items() if value is not None
            }

            # Resolve the assignee when a name or email is provided.
            if request.assignee_name or request.assignee_email:
                assignee_result = await self._resolve_assignee(request)

                if assignee_result.get("status") != "success":
                    return assignee_result

                updates["assignee_account_id"] = assignee_result["account_id"]

            if not updates:
                return self._clarification(
                    "Which Jira issue field would you like to update?"
                )

            return await self._call(
                "jira_update_issue",
                {
                    "issue_key": request.issue_key.strip().upper(),
                    **updates,
                },
            )

        if intent in ("delete_issue", "bulk_delete_issues"):
            return await self._prepare_delete(request)

        if intent == "add_comment":
            if not request.issue_key or not request.comment:
                return self._clarification(
                    "Please provide the Jira issue key and comment."
                )

            return await self._call(
                "jira_add_comment",
                {
                    "issue_key": request.issue_key.strip().upper(),
                    "comment": request.comment,
                },
            )

        if intent == "get_comments":
            if not request.issue_key:
                return self._clarification(
                    "Which Jira issue's comments should I retrieve?"
                )

            return await self._call(
                "jira_get_comments",
                {
                    "issue_key": request.issue_key.strip().upper(),
                    "start_at": request.start_at or 0,
                    "max_results": request.max_results or 50,
                },
            )

        if intent == "search_users":
            query = request.assignee_email or request.assignee_name

            if not query:
                return self._clarification(
                    "Please provide a Jira user's name or email."
                )

            return await self._call(
                "jira_search_users",
                {
                    "query": query,
                    "max_results": request.max_results or 50,
                },
            )

        if intent == "get_bulk_operation_status":
            if not request.task_id:
                return self._clarification(
                    "Please provide the Jira bulk operation task ID."
                )

            return await self._call(
                "jira_get_bulk_operation_status",
                {"task_id": request.task_id},
            )

        return self._clarification("Unsupported Jira operation.")

    async def _resolve_assignee(
        self,
        request: JiraRequest,
    ) -> dict[str, Any]:

        identifier = request.assignee_email or request.assignee_name

        if not identifier:
            return self._clarification(
                "Please provide the Jira assignee's name or email."
            )

        search_result = await self._call(
            "jira_search_users",
            {
                "query": identifier,
                "max_results": 50,
            },
        )

        if search_result.get("status") != "success":
            return search_result

        users = search_result.get("data", {}).get("users", [])

        active_users = [
            user
            for user in users
            if user.get("active") is True and user.get("account_id")
        ]

        if not active_users:
            return self._clarification(f"No active Jira user found for '{identifier}'.")

        # Prefer an exact email match.
        if request.assignee_email:
            exact_matches = [
                user
                for user in active_users
                if (user.get("email") or "").lower()
                == request.assignee_email.strip().lower()
            ]
        else:
            exact_matches = [
                user
                for user in active_users
                if (user.get("display_name") or "").lower()
                == request.assignee_name.strip().lower()
            ]

        candidates = exact_matches or active_users

        if len(candidates) > 1:
            names = "\n".join(
                f"- {user.get('display_name')} "
                f"({user.get('email') or 'Email unavailable'})"
                for user in candidates
            )

            return self._clarification(
                "Multiple Jira users match your request. "
                "Please specify which user you mean:\n\n"
                f"{names}"
            )

        selected_user = candidates[0]

        return {
            "status": "success",
            "account_id": selected_user["account_id"],
            "display_name": selected_user.get("display_name"),
            "email": selected_user.get("email"),
        }

    async def _prepare_delete(
        self,
        request: JiraRequest,
    ) -> dict[str, Any]:

        issue_keys = request.issue_keys or (
            [request.issue_key] if request.issue_key else []
        )

        try:
            issue_keys = self._normalize_issue_keys(issue_keys)
        except ValueError as exc:
            return self._clarification(str(exc))

        if not issue_keys:
            return self._clarification(
                "Please provide the Jira issue key or keys to delete."
            )

        # Retrieve every issue before creating a deletion preview.
        issues = []

        for issue_key in issue_keys:
            result = await self._call(
                "jira_get_issue",
                {"issue_key": issue_key},
            )

            if result.get("status") == "error":
                return {
                    "status": "error",
                    "message": (
                        f"Could not retrieve Jira issue {issue_key}. "
                        "No deletion preview was created."
                    ),
                }

            issues.append(result)

        pending_operation = {
            "operation": "jira_delete",
            "issue_keys": issue_keys,
            "items": issues,
        }

        preview = "\n".join(f"- {key}" for key in issue_keys)

        return {
            "status": "needs_confirmation",
            "intent": "delete",
            "pending_operation": pending_operation,
            "message": (
                "Please confirm deletion of these Jira issues:\n\n"
                f"{preview}\n\n"
                "No issues have been deleted.\n\n"
                f"To proceed, send: CONFIRM DELETE {', '.join(issue_keys)}\n"
                f"To cancel, send: CANCEL DELETE {', '.join(issue_keys)}"
            ),
        }

    async def execute_confirmed_delete(
        self,
        state: dict[str, Any],
    ) -> dict[str, Any]:
        pending = state.get("pending_operation")

        if not isinstance(pending, dict) or pending.get("operation") != "jira_delete":
            return {
                "status": "error",
                "message": "No valid pending Jira deletion was found.",
                "pending_operation": None,
            }

        try:
            issue_keys = self._normalize_issue_keys(pending.get("issue_keys", []))
        except ValueError:
            return {
                "status": "error",
                "message": "Invalid pending Jira deletion.",
                "pending_operation": pending,
                "confirmation_action": None,
            }

        if len(issue_keys) == 1:
            result = await self._call(
                "jira_delete_issue",
                {
                    "issue_key": issue_keys[0],
                    "confirm": True,
                },
            )
        else:
            result = await self._call(
                "jira_bulk_delete_issues",
                {
                    "issue_keys": issue_keys,
                    "confirm": True,
                    "send_notification": False,
                },
            )

        failed = result.get("status") == "error"

        return {
            "status": result.get("status", "unknown"),
            "intent": "delete",
            "tool_results": result,
            "message": (
                result.get("message", "Jira deletion failed.")
                if failed
                else (
                    "Jira deletion tool execution returned successfully. "
                    "Verify the deletion result before reporting completion."
                )
            ),
            "pending_operation": pending if failed else None,
            "confirmation_action": None,
        }

    async def _call(
        self,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> dict[str, Any]:

        if tool_name not in self.ALLOWED_TOOLS.values():
            raise ValueError(f"Jira tool not allowed: {tool_name}")

        try:
            result = await nestjs_client.call_jira_tool(
                tool_name,
                arguments,
            )

            if not isinstance(result, dict):
                return {
                    "status": "error",
                    "message": "Unexpected response from Jira.",
                }

            if result.get("status") == "error":
                return result

            return {
                "status": "success",
                "intent": tool_name,
                "data": result,
                "message": f"Successfully executed {tool_name}.",
            }

        except Exception as exc:
            logger.exception("Jira tool execution failed: %s", tool_name)

            return {
                "status": "error",
                "message": str(exc),
            }

    @staticmethod
    def _clarification(message: str) -> dict[str, Any]:
        return {
            "status": "needs_clarification",
            "message": message,
        }

    async def __call__(
        self,
        state: dict[str, Any],
    ) -> dict[str, Any]:

        if state.get("confirmation_action") == "confirm":
            result = await self.execute_confirmed_delete(state)
        else:
            result = await self.execute(
                question=state.get("question", ""),
                messages=state.get("messages", []),
            )

        # FastAPI ChatResponse expects tool_results to always be a list.
        tool_results = result.get("data", result.get("tool_results"))

        if tool_results is None:
            tool_results = []
        elif not isinstance(tool_results, list):
            tool_results = [tool_results]

        return {
            "jira_intent": result.get("intent"),
            "tool_results": tool_results,
            "agent_response": result.get(
                "message",
                "Jira operation completed.",
            ),
            "status": result.get("status", "error"),
            "error": (
                result.get("message") if result.get("status") == "error" else None
            ),
            "pending_operation": result.get(
                "pending_operation",
                state.get("pending_operation"),
            ),
            "confirmation_action": None,
        }

    @staticmethod
    def _normalize_issue_keys(issue_keys: list[str]) -> list[str]:
        if not isinstance(issue_keys, list) or not issue_keys:
            raise ValueError("At least one Jira issue key is required.")

        normalized = []

        for key in issue_keys:
            if not isinstance(key, str):
                raise ValueError("Invalid Jira issue key.")

            key = key.strip().upper()

            if not re.fullmatch(r"[A-Z][A-Z0-9_]*-\d+", key):
                raise ValueError(f"Invalid Jira issue key: {key}")

            normalized.append(key)

        return list(dict.fromkeys(normalized))
