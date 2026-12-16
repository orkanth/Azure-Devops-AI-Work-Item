import logging
from typing import Any, Callable
import re

from langchain_core.messages import AIMessage, HumanMessage
from uuid import UUID

logger = logging.getLogger(__name__)


def _with_conversation_turn(
    state: dict[str, Any],
    result: dict[str, Any],
) -> dict[str, Any]:
    """Append the current user question and agent response to history."""

    question = state.get("question", "")
    response = result.get("agent_response", "")

    messages = []

    if isinstance(question, str) and question.strip():
        messages.append(HumanMessage(content=question))

    if isinstance(response, str) and response.strip():
        messages.append(AIMessage(content=response))

    return {
        **result,
        "messages": messages,
    }


def _parse_confirmation_command(
    question: str,
) -> tuple[str, list[int] | None] | None:
    """Parse explicit or natural confirmation and cancellation commands."""

    normalized = " ".join(question.strip().upper().split())

    # Explicit commands:
    # CONFIRM DELETE
    # CONFIRM DELETE #172
    # CONFIRM DELETE #156, #155
    explicit_commands = {
        "CONFIRM DELETE": "confirm",
        "CANCEL DELETE": "cancel",
    }

    for command, action in explicit_commands.items():
        if normalized == command:
            return action, None

        if normalized.startswith(command + " "):
            raw_ids = normalized[len(command) :].strip()

            ids = []
            for value in raw_ids.split(","):
                value = value.strip()

                if value.startswith("#"):
                    value = value[1:].strip()

                if not value.isdigit():
                    return None

                work_item_id = int(value)

                if work_item_id <= 0:
                    return None

                ids.append(work_item_id)

            if not ids:
                return None

            return action, list(dict.fromkeys(ids))

    # Natural confirmation and cancellation commands.
    natural_commands = {
        "confirm": {
            "YES",
            "YES PLEASE",
            "YES, PROCEED",
            "YES PROCEED",
            "YES, DELETE",
            "YES DELETE",
            "YES, DELETE IT",
            "YES DELETE IT",
            "CONFIRM",
            "CONFIRM IT",
            "CONFIRM DELETION",
            "DELETE",
            "DELETE IT",
            "PROCEED",
            "PROCEED PLEASE",
            "GO AHEAD",
            "DO IT",
            "APPROVE",
            "APPROVED",
            "OK",
            "OKAY",
        },
        "cancel": {
            "NO",
            "NO THANKS",
            "CANCEL",
            "CANCEL IT",
            "CANCEL DELETION",
            "STOP",
            "DON'T DELETE",
            "DO NOT DELETE",
        },
    }

    for action, commands in natural_commands.items():
        if normalized in commands:
            return action, None

    return None


def _parse_jira_confirmation_command(
    question: str,
) -> tuple[str, list[str] | None] | None:
    """Parse explicit Jira deletion confirmation and cancellation commands."""

    normalized = " ".join(question.strip().upper().split())

    natural_commands = {
        "confirm": {
            "YES",
            "YES PLEASE",
            "YES, PROCEED",
            "YES PROCEED",
            "YES, DELETE",
            "YES DELETE",
            "YES, DELETE IT",
            "YES DELETE IT",
            "CONFIRM",
            "CONFIRM IT",
            "CONFIRM DELETION",
            "DELETE",
            "DELETE IT",
            "PROCEED",
            "PROCEED PLEASE",
            "GO AHEAD",
            "DO IT",
            "APPROVE",
            "APPROVED",
            "OK",
            "OKAY",
        },
        "cancel": {
            "NO",
            "NO THANKS",
            "CANCEL",
            "CANCEL IT",
            "CANCEL DELETION",
            "STOP",
            "DON'T DELETE",
            "DO NOT DELETE",
        },
    }

    for action, commands in natural_commands.items():
        if normalized in commands:
            return action, None

    for prefix, action in (
        ("CONFIRM DELETE", "confirm"),
        ("CANCEL DELETE", "cancel"),
    ):
        if normalized == prefix:
            return action, None

        if normalized.startswith(prefix + " "):
            raw_keys = normalized[len(prefix) :].strip()
            issue_keys = [key.strip().lstrip("#") for key in raw_keys.split(",")]

            if not issue_keys or any(
                not re.fullmatch(r"[A-Z][A-Z0-9_]*-\d+", key) for key in issue_keys
            ):
                return None

            return action, list(dict.fromkeys(issue_keys))

    return None


async def initialize_request_node(
    state: dict[str, Any],
) -> dict[str, Any]:
    return {
        "intent": "",
        "jira_intent": None, 
        "next_agent": "",
        "work_item_intent": None,
        "filters": {},
        "assignee_name": None,
        "assignee_email": None,
        "tool_results": [],
        "agent_response": "",
        "document_reference": None,
        "retrieved_context": "",
        "sources": [],
        "citation_validation": None,
        "evidence_verification": None,
        "evidence_verification_error": None,
        "status": "processing",
        "error": None,
        "clarification_options": [],
        "proposal": {},
        "publish_id": "",
        "publishing_result": {},
        "confirmation_action": None,
    }


def create_graph_nodes(
    supervisor_agent: Any,
    work_items_agent: Any,
    users_agent: Any,
    rag_agent: Any,
    generation_agent: Any | None = None,
    documents_agent: Any | None = None,
    jira_agent: Any | None = None,
) -> dict[str, Callable]:
    """
    Create LangGraph nodes from the existing specialist agents.

    The graph coordinates agents; business logic stays inside
    the individual agents and their services.
    """

    async def supervisor_node(state: dict[str, Any]) -> dict[str, Any]:
        """Handle pending deletion confirmations before LLM routing."""

        question = state.get("question", "")
        question = question.strip() if isinstance(question, str) else ""
        pending = state.get("pending_operation")

        operation = pending.get("operation") if isinstance(pending, dict) else None

        if operation == "jira_delete":
            command = _parse_jira_confirmation_command(question)
        else:
            command = _parse_confirmation_command(question)

        if command:
            action, command_ids = command

            if not isinstance(pending, dict):
                message = (
                    "There is no pending deletion to confirm or cancel. "
                    "Please request a deletion first."
                )
                return {
                    "next_agent": "clarification",
                    "intent": "clarification",
                    "status": "needs_clarification",
                    "agent_response": message,
                    "confirmation_action": None,
                    "error": None,
                }

            operation = pending.get("operation")

            # -------------------------------------------------
            # JIRA DELETION CONFIRMATION
            # -------------------------------------------------
            if operation == "jira_delete":

                pending_keys = pending.get("issue_keys")

                if not isinstance(pending_keys, list) or not pending_keys:
                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "status": "error",
                        "agent_response": (
                            "The pending Jira deletion contains invalid issue keys. "
                            "Please request the deletion preview again."
                        ),
                        "pending_operation": None,
                        "confirmation_action": None,
                        "error": "Invalid pending Jira issue keys.",
                    }

                pending_keys = [
                    key.strip().upper()
                    for key in pending_keys
                    if isinstance(key, str)
                ]

                if (
                    len(pending_keys) == 0
                    or any(
                        not re.fullmatch(r"[A-Z][A-Z0-9_]*-\d+", key)
                        for key in pending_keys
                    )
                ):
                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "status": "error",
                        "agent_response": (
                            "The pending Jira deletion contains invalid issue keys. "
                            "Please request the deletion preview again."
                        ),
                        "pending_operation": None,
                        "confirmation_action": None,
                        "error": "Invalid pending Jira issue keys.",
                    }

                pending_keys = list(dict.fromkeys(pending_keys))

                if command_ids is not None and set(command_ids) != set(pending_keys):
                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "status": "needs_clarification",
                        "agent_response": (
                            f"The pending Jira deletion is for {', '.join(pending_keys)}, "
                            f"not {', '.join(command_ids)}. "
                            "Please confirm the correct issue keys."
                        ),
                        "confirmation_action": None,
                        "error": None,
                    }

                if action == "cancel":
                    logger.info(
                        "Jira deletion cancelled for issue keys: %s",
                        pending_keys,
                    )

                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "status": "success",
                        "agent_response": (
                            f"Deletion of Jira issues {', '.join(pending_keys)} "
                            "has been cancelled. No changes were made."
                        ),
                        "pending_operation": None,
                        "confirmation_action": None,
                        "error": None,
                    }

                logger.info(
                    "Jira deletion confirmation received for issue keys: %s",
                    pending_keys,
                )

                return {
                    "next_agent": "jira",
                    "intent": "jira",
                    "jira_intent": "delete_issue",
                    "status": "routing",
                    "pending_operation": {
                        **pending,
                        "issue_keys": pending_keys,
                    },
                    "confirmation_action": "confirm",
                    "error": None,
                }

            # -------------------------------------------------
            # DOCUMENT DELETION CONFIRMATION
            # -------------------------------------------------
            if operation == "delete_document":

                document_id = pending.get("document_id")
                pending_project_id = pending.get("project_id")
                current_project_id = state.get("project_id")

                try:
                    if not isinstance(document_id, str):
                        raise ValueError("Document ID must be a string.")

                    UUID(document_id)
                except (ValueError, TypeError, AttributeError):
                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "status": "error",
                        "agent_response": (
                            "The pending document deletion contains an invalid "
                            "document ID. Please request the deletion preview again."
                        ),
                        "pending_operation": None,
                        "confirmation_action": None,
                        "error": "Invalid pending document ID.",
                    }

                if (
                    not isinstance(pending_project_id, str)
                    or not isinstance(current_project_id, str)
                    or pending_project_id != current_project_id
                ):
                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "status": "error",
                        "agent_response": (
                            "The pending document deletion does not match the "
                            "current project. Please request the deletion again."
                        ),
                        "pending_operation": None,
                        "confirmation_action": None,
                        "error": "Pending document project mismatch.",
                    }

                # Document confirmation must not contain work-item IDs.
                if command_ids is not None:
                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "status": "needs_clarification",
                        "agent_response": (
                            "This is a document deletion, not a work-item deletion. "
                            "Reply YES to confirm or NO to cancel."
                        ),
                        "confirmation_action": None,
                        "error": None,
                    }

                if action == "cancel":
                    logger.info(
                        "Document deletion cancelled: %s",
                        document_id,
                    )

                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "status": "success",
                        "agent_response": (
                            f"Deletion of document "
                            f"'{pending.get('file_name', document_id)}' "
                            "has been cancelled. No changes were made."
                        ),
                        "pending_operation": None,
                        "confirmation_action": None,
                        "error": None,
                    }

                logger.info(
                    "Document deletion confirmation received: %s",
                    document_id,
                )

                return {
                    "next_agent": "documents",
                    "intent": "documents",
                    "status": "routing",
                    "pending_operation": pending,
                    "confirmation_action": "confirm",
                    "error": None,
                }

            # -------------------------------------------------
            # JIRA ISSUE DELETION CONFIRMATION
            # -------------------------------------------------
            if operation == "jira_delete":

                pending_keys = pending.get("issue_keys")

                if (
                    not isinstance(pending_keys, list)
                    or not pending_keys
                    or any(
                        not isinstance(key, str)
                        or not re.fullmatch(
                            r"[A-Z][A-Z0-9_]*-\d+",
                            key.strip().upper(),
                        )
                        for key in pending_keys
                    )
                ):
                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "status": "error",
                        "agent_response": (
                            "The pending Jira deletion contains invalid issue keys. "
                            "Please request the deletion preview again."
                        ),
                        "pending_operation": None,
                        "confirmation_action": None,
                        "error": "Invalid pending Jira issue keys.",
                    }

                pending_keys = list(
                    dict.fromkeys(key.strip().upper() for key in pending_keys)
                )

                if command_ids is not None and {
                    key.upper() for key in command_ids
                } != set(pending_keys):
                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "status": "needs_clarification",
                        "agent_response": (
                            "The confirmation issue keys do not match "
                            "the pending Jira deletion. Please confirm "
                            "the correct Jira issue keys."
                        ),
                        "confirmation_action": None,
                        "error": None,
                    }

                if action == "cancel":
                    logger.info(
                        "Jira deletion cancelled for issues: %s",
                        pending_keys,
                    )

                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "status": "success",
                        "agent_response": (
                            f"Jira deletion cancelled for {', '.join(pending_keys)}. "
                            "No changes were made."
                        ),
                        "pending_operation": None,
                        "confirmation_action": None,
                        "error": None,
                    }

                logger.info(
                    "Jira deletion confirmation received: %s",
                    pending_keys,
                )

                return {
                    "next_agent": "jira",
                    "intent": "jira",
                    "status": "routing",
                    "pending_operation": pending,
                    "confirmation_action": "confirm",
                    "error": None,
                }

            # -------------------------------------------------
            # EXISTING WORK-ITEM DELETION CONFIRMATION
            # -------------------------------------------------

            if operation == "jira_delete":
                pending_keys = pending.get("issue_keys", [])

                return {
                    "next_agent": "clarification",
                    "intent": "clarification",
                    "status": "needs_clarification",
                    "agent_response": (
                        f"Jira deletion of {', '.join(pending_keys)} "
                        "is awaiting confirmation. "
                        "Reply YES to proceed or NO to cancel. "
                        "No changes have been made."
                    ),
                    "pending_operation": pending,
                    "confirmation_action": None,
                    "error": None,
                }

            if operation == "delete":

                pending_ids = pending.get("work_item_ids")

                if pending_ids is None:
                    pending_id = pending.get("work_item_id")
                    pending_ids = [pending_id] if pending_id is not None else []

                if (
                    not isinstance(pending_ids, list)
                    or not pending_ids
                    or any(
                        not isinstance(item_id, int)
                        or isinstance(item_id, bool)
                        or item_id <= 0
                        for item_id in pending_ids
                    )
                ):
                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "status": "error",
                        "agent_response": (
                            "The pending deletion contains invalid work-item IDs. "
                            "Please request the deletion preview again."
                        ),
                        "confirmation_action": None,
                        "error": "Invalid pending work-item IDs.",
                    }

                pending_ids = list(dict.fromkeys(pending_ids))

                if command_ids is not None and set(command_ids) != set(pending_ids):
                    pending_ids_text = ", ".join(
                        f"#{item_id}" for item_id in pending_ids
                    )
                    command_ids_text = ", ".join(
                        f"#{item_id}" for item_id in command_ids
                    )

                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "status": "needs_clarification",
                        "agent_response": (
                            f"The pending deletion is for work items "
                            f"{pending_ids_text}, not {command_ids_text}. "
                            "Please confirm the correct IDs."
                        ),
                        "confirmation_action": None,
                        "error": None,
                    }

                if action == "cancel":
                    logger.info(
                        "Deletion cancelled for work items: %s",
                        pending_ids,
                    )

                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "status": "needs_clarification",
                        "agent_response": (
                            f"Deletion of work items {pending_ids} cancelled. "
                            "No changes were made."
                        ),
                        "pending_operation": None,
                        "confirmation_action": None,
                        "error": None,
                    }

                logger.info(
                    "Deletion confirmation received for work items: %s",
                    pending_ids,
                )

                return {
                    "next_agent": "work_items",
                    "intent": "work_items",
                    "status": "routing",
                    "confirmation_action": "confirm",
                    "error": None,
                }
            # Normal requests continue through LLM-based supervisor routing.

            # A confirmation must not execute an unrelated pending operation.
            return {
                "next_agent": "clarification",
                "intent": "clarification",
                "status": "needs_clarification",
                "agent_response": (
                    "There is no supported pending deletion to confirm or cancel."
                ),
                "confirmation_action": None,
                "error": None,
            }

        # -------------------------------------------------
        # BLOCK UNRELATED REQUESTS WHILE DELETION IS PENDING
        # -------------------------------------------------
        if isinstance(pending, dict):
            operation = pending.get("operation")

            if operation == "delete_document":
                # Keep your existing document blocking logic.

            if operation == "delete":
                # Keep your existing Azure DevOps blocking logic.

            if operation == "jira_delete":
                pending_keys = pending.get("issue_keys", [])

                return {
                    "next_agent": "clarification",
                    "intent": "clarification",
                    "status": "needs_clarification",
                    "agent_response": (
                        f"Deletion of Jira issues {', '.join(pending_keys)} "
                        "is awaiting confirmation. "
                        "Reply YES or CONFIRM DELETE to proceed. "
                        "Reply NO or CANCEL DELETE to cancel. "
                        "No changes have been made."
                    ),
                    "pending_operation": pending,
                    "confirmation_action": None,
                    "error": None,
                }
                
        if operation == "jira_delete":
            pending_keys = pending.get("issue_keys", [])

            return {
                "next_agent": "clarification",
                "intent": "clarification",
                "status": "needs_clarification",
                "agent_response": (
                    f"Deletion of Jira issues {', '.join(pending_keys)} "
                    "is awaiting confirmation. "
                    "Reply YES or CONFIRM DELETE to proceed. "
                    "Reply NO or CANCEL DELETE to cancel. "
                    "No changes have been made."
                ),
                "pending_operation": pending,
                "confirmation_action": None,
                "error": None,
            }

        # Normal requests continue through LLM-based supervisor routing.
        result = await supervisor_agent(state)

        return {
            **result,
            "confirmation_action": None,
        }

    async def response_node(state: dict[str, Any]) -> dict[str, Any]:
        """Persist Supervisor clarification and error responses."""

        return _with_conversation_turn(
            state,
            {
                "agent_response": state.get("agent_response", ""),
                "status": state.get("status", "error"),
                "error": state.get("error"),
                "pending_operation": state.get("pending_operation"),
                "confirmation_action": state.get("confirmation_action"),
                "work_item_intent": None,
                "tool_results": [],
                "filters": {},
                "assignee_name": None,
                "assignee_email": None,
                "clarification_options": [],
                "sources": [],
            },
        )

    async def work_items_node(state: dict[str, Any]) -> dict[str, Any]:
        result = await work_items_agent(state)
        return _with_conversation_turn(state, result)

    async def users_node(state: dict[str, Any]) -> dict[str, Any]:
        result = await users_agent(state)
        return _with_conversation_turn(state, result)

    async def rag_node(state: dict[str, Any]) -> dict[str, Any]:
        question = state.get("question")
        project_id = state.get("project_id")

        if not isinstance(question, str) or not question.strip():
            return _with_conversation_turn(
                state,
                {
                    "status": "error",
                    "error": "A question is required for document search.",
                    "agent_response": "Please provide a question.",
                },
            )

        if not isinstance(project_id, str) or not project_id.strip():
            return _with_conversation_turn(
                state,
                {
                    "status": "error",
                    "error": "A project_id is required for document search.",
                    "agent_response": "Please specify the project.",
                },
            )

        try:
            result = await rag_agent.answer_question(
                question=question,
                project_id=project_id,
                document_reference=state.get("document_reference"),
            )

            return _with_conversation_turn(
                state,
                {
                    "agent_response": result["answer"],
                    "retrieved_context": result.get("context", ""),
                    "sources": result.get("sources", []),
                    "citation_validation": result.get("citation_validation"),
                    "evidence_verification": result.get("evidence_verification"),
                    "evidence_verification_error": result.get(
                        "evidence_verification_error"
                    ),
                    "status": "success",
                    "error": None,
                },
            )

        except Exception:
            logger.exception("RAG node execution failed.")

            return _with_conversation_turn(
                state,
                {
                    "status": "error",
                    "error": "Document question answering failed.",
                    "agent_response": (
                        "I couldn't answer the question using the project documents."
                    ),
                    "retrieved_context": "",
                    "sources": [],
                },
            )

    async def generation_node(state: dict[str, Any]) -> dict[str, Any]:
        if generation_agent is None:
            return _with_conversation_turn(
                state,
                {
                    "status": "error",
                    "error": "Generation Agent is not configured.",
                    "agent_response": "Work-item generation is currently unavailable.",
                },
            )

        result = await generation_agent(state)
        return _with_conversation_turn(state, result)

    async def documents_node(state: dict[str, Any]) -> dict[str, Any]:
        if documents_agent is None:
            return _with_conversation_turn(
                state,
                {
                    "status": "error",
                    "error": "Documents Agent is not configured.",
                    "agent_response": ("Document management is currently unavailable."),
                },
            )

        try:
            result = await documents_agent(state)
            return _with_conversation_turn(state, result)

        except Exception:
            logger.exception("Documents Agent execution failed.")

            return _with_conversation_turn(
                state,
                {
                    "status": "error",
                    "error": "Document management operation failed.",
                    "agent_response": (
                        "I couldn't complete the document management request."
                    ),
                },
            )

    async def jira_node(state: dict[str, Any]) -> dict[str, Any]:
        if jira_agent is None:
            return _with_conversation_turn(
                state,
                {
                    "status": "error",
                    "error": "Jira Agent is not configured.",
                    "agent_response": "Jira integration is currently unavailable.",
                    "tool_results": [],
                },
            )

        try:
            result = await jira_agent(state)
            return _with_conversation_turn(state, result)

        except Exception:
            logger.exception("Jira Agent execution failed.")

            return _with_conversation_turn(
                state,
                {
                    "status": "error",
                    "error": "Jira Agent execution failed.",
                    "agent_response": "I couldn't complete the Jira request.",
                    "tool_results": [],
                },
            )

    return {
        "initialize_request": initialize_request_node,
        "supervisor": supervisor_node,
        "response": response_node,
        "work_items": work_items_node,
        "users": users_node,
        "rag": rag_node,
        "generation": generation_node,
        "documents": documents_node,
        "jira": jira_node,
    }


def initialize_request_state(
    state: dict[str, Any],
) -> dict[str, Any]:
    """
    Clear outputs from the previous request while preserving
    conversation history and pending confirmation operations.
    """

    return {
        "intent": "",
        "next_agent": "",
        "work_item_intent": None,
        "filters": {},
        "assignee_name": None,
        "assignee_email": None,
        "tool_results": [],
        "agent_response": "",
        "document_reference": None,
        "retrieved_context": "",
        "sources": [],
        "citation_validation": None,
        "evidence_verification": None,
        "evidence_verification_error": None,
        "status": "processing",
        "error": None,
        "clarification_options": [],
        "proposal": {},
        "publish_id": "",
        "publishing_result": {},
        "confirmation_action": None,
    }
