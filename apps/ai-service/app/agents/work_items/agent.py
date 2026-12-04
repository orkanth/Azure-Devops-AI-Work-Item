import logging
from typing import Any, Literal

from langchain_core.messages import (
    AnyMessage,
    HumanMessage,
    SystemMessage,
)
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from app.core.config import settings
from app.tools.registry import get_all_tools
from pydantic import BaseModel, Field
from app.agents.work_items.prompts import WORK_ITEM_SYSTEM_PROMPT

logger = logging.getLogger(__name__)


class WorkItemRequest(BaseModel):
    """Structured interpretation of a work-item request."""

    intent: Literal[
        "list",
        "count",
        "search",
        "get_by_id",
        "assign",
        "update",
        "other",
        "delete",
    ]

    assignee_name: str | None = None
    assignee_email: str | None = None
    from_assignee_name: str | None = None
    from_assignee_email: str | None = None
    work_item_type: str | None = None
    state: str | None = None
    priority: int | None = None
    is_assigned: bool | None = None

    # Support single and multiple work-item references.
    work_item_id: int | None = None
    work_item_ids: list[int] = Field(default_factory=list)


class WorkItemsAgent:

    def __init__(self, llm=None, tools=None):

        self.llm = llm or ChatOpenAI(
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            use_responses_api=True,
        )

        self.tools = tools if tools is not None else get_all_tools()

        self.tool_map = {tool.name: tool for tool in self.tools}

        self.get_users_tool = self.tool_map.get("get_users")
        self.get_work_items_tool = self.tool_map.get("get_work_items")
        self.get_work_item_by_id_tool = self.tool_map.get("get_work_item_by_id")
        self.assign_work_item_tool = self.tool_map.get("assign_work_item")
        self.update_work_item_tool = self.tool_map.get("update_work_item")
        self.delete_work_item_tool = self.tool_map.get("delete_work_item")
        self.request_llm = self.llm.with_structured_output(WorkItemRequest)

        if self.get_users_tool is None:
            raise ValueError("get_users tool is not registered.")

        if self.get_work_item_by_id_tool is None:
            raise ValueError("get_work_item_by_id tool is not registered.")

        if self.get_work_items_tool is None:
            raise ValueError("get_work_items tool is not registered.")

        if self.assign_work_item_tool is None:
            raise ValueError("assign_work_item tool is not registered.")
        if self.delete_work_item_tool is None:
            raise ValueError("delete_work_item tool is not registered.")

    async def execute(
        self,
        question: str,
        messages: list[AnyMessage] | None = None,
    ) -> dict[str, Any]:
        """Interpret and execute a work-item request using conversation history."""

        if not isinstance(question, str) or not question.strip():
            raise ValueError("Question cannot be empty.")

        conversation = messages or []

        # Only include valid LangChain messages.
        conversation = [
            message
            for message in conversation
            if isinstance(message, HumanMessage)
            or message.__class__.__name__ == "AIMessage"
        ]

        # Step 1: Understand the current request and its context.
        request = await self.request_llm.ainvoke(
            [
                SystemMessage(content=WORK_ITEM_SYSTEM_PROMPT),
                *conversation,
                HumanMessage(content=question.strip()),
            ]
        )

        logger.info(
            "Work-item request interpreted: intent=%s, assignee=%s, "
            "state=%s, priority=%s",
            request.intent,
            request.assignee_name,
            request.state,
            request.priority,
        )

        # Handle retrieval of one or multiple specific work items.
        if request.intent == "get_by_id":

            requested_ids = request.work_item_ids or (
                [request.work_item_id] if request.work_item_id is not None else []
            )

            # Remove duplicates while preserving the requested order.
            requested_ids = list(dict.fromkeys(requested_ids))

            if not requested_ids or any(
                not isinstance(item_id, int) or item_id <= 0
                for item_id in requested_ids
            ):
                return {
                    "status": "needs_clarification",
                    "message": "Please provide valid work item IDs.",
                }

            work_items = []
            failed_ids = []

            for item_id in requested_ids:

                item = await self._execute_tool(
                    self.get_work_item_by_id_tool,
                    {"work_item_id": item_id},
                )

                if (
                    not isinstance(item, dict)
                    or item.get("status") == "error"
                    or item.get("id") != item_id
                ):
                    failed_ids.append(item_id)
                    continue

                work_items.append(item)

            if not work_items:
                return {
                    "status": "not_found",
                    "intent": "get_by_id",
                    "total": 0,
                    "work_items": [],
                    "failed_ids": failed_ids,
                    "message": (
                        "Could not retrieve the requested work items: "
                        + ", ".join(f"#{item_id}" for item_id in failed_ids)
                    ),
                }

            message = (
                f"Successfully retrieved {len(work_items)} "
                f"of {len(requested_ids)} requested work items."
            )

            if failed_ids:
                message += "\nCould not retrieve: " + ", ".join(
                    f"#{item_id}" for item_id in failed_ids
                )

            return {
                "status": "success",
                "intent": "get_by_id",
                "work_item_ids": requested_ids,
                "total": len(work_items),
                "work_items": work_items,
                "failed_ids": failed_ids,
                "message": message,
            }

        # Handle deletion preview. This branch must never delete any item.
        if request.intent == "delete":

            work_item_ids = request.work_item_ids or (
                [request.work_item_id] if request.work_item_id is not None else []
            )

            # Remove duplicates while preserving the user's requested order.
            work_item_ids = list(dict.fromkeys(work_item_ids))

            if not work_item_ids:
                return {
                    "status": "needs_clarification",
                    "message": "Please provide at least one valid work item ID to delete.",
                }

            # Validate every ID before looking up any work items.
            if any(
                isinstance(work_item_id, bool)
                or not isinstance(work_item_id, int)
                or work_item_id <= 0
                for work_item_id in work_item_ids
            ):
                return {
                    "status": "needs_clarification",
                    "message": "All work item IDs must be positive integers.",
                }

            work_items = []
            not_found_ids = []

            # Retrieve every requested work item. Do not create a partial preview.
            for work_item_id in work_item_ids:
                work_item = await self._execute_tool(
                    self.get_work_item_by_id_tool,
                    {"work_item_id": work_item_id},
                )

                logger.info(
                    "Delete preview lookup: id=%s, tool=%s, result_type=%s",
                    work_item_id,
                    self.get_work_item_by_id_tool.name,
                    type(work_item).__name__,
                )

                # Azure DevOps returns None when the work item is not found.
                if work_item is None:
                    not_found_ids.append(work_item_id)
                    continue

                # Retrieval failure: stop without creating a preview.
                if (
                    not isinstance(work_item, dict)
                    or work_item.get("status") == "error"
                ):
                    return self._error_response(
                        f"Unable to retrieve work item #{work_item_id} "
                        "for deletion preview. No items have been deleted."
                    )

                if work_item.get("id") != work_item_id:
                    return self._error_response(
                        f"The retrieved work item ID does not match "
                        f"the requested ID #{work_item_id}. "
                        "No items have been deleted."
                    )

                work_items.append(work_item)

            # If any requested item is missing, do not offer partial confirmation.
            if not_found_ids:
                missing_ids = ", ".join(f"#{item_id}" for item_id in not_found_ids)

                return {
                    "status": "not_found",
                    "intent": "delete",
                    "work_item_ids": work_item_ids,
                    "not_found_ids": not_found_ids,
                    "message": (
                        f"The following work items were not found in Azure DevOps: "
                        f"{missing_ids}.\n\n"
                        "No deletion preview was created, and no items have been deleted. "
                        "Please check the IDs and try again."
                    ),
                }

            # Build the pending operation only after every item is validated.
            pending_items = [
                {
                    "work_item_id": work_item["id"],
                    "title": work_item.get("title") or "Untitled",
                    "type": work_item.get("type"),
                    "state": work_item.get("state"),
                    "url": work_item.get("url"),
                }
                for work_item in work_items
            ]

            pending_operation = {
                "operation": "delete",
                "work_item_ids": work_item_ids,
                "items": pending_items,
            }

            # Preserve legacy fields for existing single-item confirmation flows.
            if len(pending_items) == 1:
                pending_operation.update(
                    {
                        "work_item_id": pending_items[0]["work_item_id"],
                        "title": pending_items[0]["title"],
                        "type": pending_items[0]["type"],
                        "state": pending_items[0]["state"],
                        "url": pending_items[0]["url"],
                    }
                )

            preview_lines = [
                f"#{item['work_item_id']} - {item['title']} ({item['type']})"
                for item in pending_items
            ]

            ids_text = ", ".join(f"#{item_id}" for item_id in work_item_ids)

            message = (
                "Please confirm deletion of the following work items:\n\n"
                + "\n".join(preview_lines)
                + "\n\nNo changes have been made.\n\n"
                + f"To proceed, send: CONFIRM DELETE {ids_text}\n"
                + f"To cancel, send: CANCEL DELETE {ids_text}"
            )

            return {
                "status": "needs_confirmation",
                "intent": "delete",
                "work_item_id": work_item_ids[0] if len(work_item_ids) == 1 else None,
                "work_item_ids": work_item_ids,
                "total": len(work_items),
                "work_items": work_items,
                "pending_operation": pending_operation,
                "message": message,
            }

        # Handle single, multiple and bulk work-item assignments.
        if request.intent == "assign":

            # Step 1: Determine whether this is an ID-based or bulk assignment.
            work_item_ids = request.work_item_ids or (
                [request.work_item_id] if request.work_item_id is not None else []
            )

            work_item_ids = list(dict.fromkeys(work_item_ids))

            is_bulk_reassignment = bool(
                request.from_assignee_name or request.from_assignee_email
            )

            if not work_item_ids and not is_bulk_reassignment:
                return {
                    "status": "needs_clarification",
                    "message": "Which work item or whose work items should I assign?",
                }

            # Step 2: Resolve the destination assignee.
            if not request.assignee_name and not request.assignee_email:
                return {
                    "status": "needs_clarification",
                    "message": "Who should receive these work items?",
                }

            target = await self._resolve_assignee(
                assignee_name=request.assignee_name,
                assignee_email=request.assignee_email,
            )

            if target["status"] != "success":
                return target

            target_email = target["assignee_email"]
            target_name = target["assignee_name"]

            # Step 3: Discover work items when this is a bulk reassignment.
            if is_bulk_reassignment:

                source = await self._resolve_assignee(
                    assignee_name=request.from_assignee_name,
                    assignee_email=request.from_assignee_email,
                )

                if source["status"] != "success":
                    return source

                retrieval_filters = {
                    "assigned_to": source["assignee_email"],
                    "type": request.work_item_type,
                    "state": request.state,
                    "priority": request.priority,
                }

                retrieval_filters = {
                    key: value
                    for key, value in retrieval_filters.items()
                    if value is not None
                }

                source_items = await self._execute_tool(
                    self.get_work_items_tool,
                    retrieval_filters,
                )

                if not isinstance(source_items, list):
                    return self._error_response(
                        "Could not retrieve the source assignee's work items."
                    )

                work_item_ids = [
                    item["id"]
                    for item in source_items
                    if isinstance(item, dict)
                    and isinstance(item.get("id"), int)
                    and item["id"] > 0
                ]

                if not work_item_ids:
                    return {
                        "status": "not_found",
                        "message": (
                            f"No work items found assigned to "
                            f"{source['assignee_name']}."
                        ),
                    }

                logger.info(
                    "Bulk reassignment: found %s work items for %s.",
                    len(work_item_ids),
                    source["assignee_name"],
                )

            # Step 4: Assign and verify each work item.
            successful_items = []
            failed_items = []

            for work_item_id in work_item_ids:

                assignment_result = await self._execute_tool(
                    self.assign_work_item_tool,
                    {
                        "work_item_id": work_item_id,
                        "assigned_to": target_email,
                    },
                )

                if (
                    not isinstance(assignment_result, dict)
                    or assignment_result.get("status") == "error"
                ):
                    failed_items.append(
                        {
                            "work_item_id": work_item_id,
                            "message": (
                                assignment_result.get("message", "Assignment failed.")
                                if isinstance(assignment_result, dict)
                                else "Unexpected assignment response."
                            ),
                        }
                    )
                    continue

                updated_item = await self._execute_tool(
                    self.get_work_item_by_id_tool,
                    {"work_item_id": work_item_id},
                )

                if (
                    not isinstance(updated_item, dict)
                    or updated_item.get("status") == "error"
                ):
                    failed_items.append(
                        {
                            "work_item_id": work_item_id,
                            "message": "Assignment verification failed.",
                        }
                    )
                    continue

                actual_email = (
                    updated_item.get("assignedToEmail")
                    or updated_item.get("assignedTo")
                    or ""
                )

                if actual_email.strip().casefold() != target_email.casefold():
                    failed_items.append(
                        {
                            "work_item_id": work_item_id,
                            "message": "Assignment could not be verified.",
                        }
                    )
                    continue

                successful_items.append(updated_item)

            # Step 5: Build the result.
            success_count = len(successful_items)
            total_count = len(work_item_ids)

            successful_details = [
                f"#{item['id']} - {item.get('title', 'Untitled')}"
                for item in successful_items
            ]

            if failed_items:
                failed_details = [
                    f"#{item['work_item_id']}: {item['message']}"
                    for item in failed_items
                ]

                message = (
                    f"Assigned {success_count} of {total_count} work items "
                    f"to {target_name}."
                )

                if successful_details:
                    message += "\nSuccessful: " + "; ".join(successful_details)

                message += "\nFailed: " + "; ".join(failed_details)

                return {
                    "status": "error",
                    "intent": "assign",
                    "assignee_name": target_name,
                    "assignee_email": target_email,
                    "total": success_count,
                    "work_items": successful_items,
                    "failed_items": failed_items,
                    "message": message,
                }

            return {
                "status": "success",
                "intent": "assign",
                "assignee_name": target_name,
                "assignee_email": target_email,
                "total": success_count,
                "work_items": successful_items,
                "message": (
                    f"Successfully assigned {success_count} work items "
                    f"to {target_name}: " + "; ".join(successful_details)
                ),
            }
        # Handle work-item updates.
        if request.intent == "update":

            if request.work_item_id is None or request.work_item_id <= 0:
                return {
                    "status": "needs_clarification",
                    "message": "Which work item should I update?",
                }

            updates: dict[str, str] = {}

            # Include state only when the user requested a state change.
            if request.state is not None:
                if not request.state.strip():
                    return {
                        "status": "needs_clarification",
                        "message": "What state should I set for this work item?",
                    }

                updates["state"] = request.state.strip()

            # Convert the structured priority integer into the label
            # expected by the NestJS UpdateWorkItemDto.
            priority_map = {
                1: "Critical",
                2: "High",
                3: "Medium",
                4: "Low",
            }

            if request.priority is not None:
                if request.priority not in priority_map:
                    return {
                        "status": "needs_clarification",
                        "message": (
                            "Please specify a valid priority: "
                            "Critical, High, Medium or Low."
                        ),
                    }

                updates["priority"] = priority_map[request.priority]

            # At least one supported update field is required.
            if not updates:
                return {
                    "status": "needs_clarification",
                    "message": (
                        "Which field would you like to update, "
                        "and what value should I use?"
                    ),
                }

            if self.update_work_item_tool is None:
                return self._error_response(
                    "The work-item update tool is not registered."
                )

            updated_item = await self._execute_tool(
                self.update_work_item_tool,
                {
                    "work_item_id": request.work_item_id,
                    "updates": updates,
                },
            )

            if (
                not isinstance(updated_item, dict)
                or updated_item.get("status") == "error"
            ):
                error_message = (
                    updated_item.get("message", "Unknown update error.")
                    if isinstance(updated_item, dict)
                    else "Unexpected response from update tool."
                )

                if (
                    isinstance(updated_item, dict)
                    and updated_item.get("status_code") == 400
                    and "Allowed states:" in error_message
                ):
                    return {
                        "status": "needs_clarification",
                        "intent": "update",
                        "work_item_id": request.work_item_id,
                        "message": (
                            f"{error_message} Which state would you like to use?"
                        ),
                    }

                return self._error_response(error_message)

            updated_fields = ", ".join(
                f"{field}: {value}" for field, value in updates.items()
            )

            return {
                "status": "success",
                "intent": "update",
                "work_item_id": request.work_item_id,
                "state": updates.get("state"),
                "priority": request.priority,
                "total": 1,
                "work_items": [updated_item],
                "message": (
                    f"Successfully updated work item "
                    f"#{request.work_item_id}. Updated fields: {updated_fields}."
                ),
            }
        # Step 2: Build filters from structured LLM output.
        filters = {
            "type": request.work_item_type,
            "state": request.state,
            "priority": request.priority,
            "is_assigned": request.is_assigned,
        }

        filters = {key: value for key, value in filters.items() if value is not None}

        resolved_email = None

        # Step 3: Resolve a specifically requested assignee.
        resolved_email = None

        if request.assignee_name or request.assignee_email:

            assignee = await self._resolve_assignee(
                assignee_name=request.assignee_name,
                assignee_email=request.assignee_email,
            )

            if assignee["status"] != "success":
                return assignee

            resolved_email = assignee["assignee_email"]

        # Step 4: Apply the verified email filter.
        if resolved_email:
            filters["assigned_to"] = resolved_email

        # Step 5: Retrieve work items.
        work_items = await self._execute_tool(
            self.get_work_items_tool,
            filters,
        )

        if not isinstance(work_items, list):
            return self._error_response("Azure DevOps work-item retrieval failed.")

        logger.info(
            "Retrieved %s Azure DevOps work items.",
            len(work_items),
        )

        return {
            "status": "success",
            "intent": request.intent,
            "assignee_email": resolved_email,
            "filters": filters,
            "total": len(work_items),
            "work_items": work_items,
            "assignee_name": request.assignee_name,
        }

    async def _resolve_assignee(
        self,
        assignee_name: str | None = None,
        assignee_email: str | None = None,
    ) -> dict[str, Any]:

        identifier = assignee_email or assignee_name

        if not identifier:
            return {
                "status": "needs_clarification",
                "message": "Please specify the assignee name or email.",
            }

        users = await self._execute_tool(
            self.get_users_tool,
            {"name": identifier},
        )

        if not isinstance(users, list):
            return self._error_response("Azure DevOps user lookup failed.")

        if not users:
            return {
                "status": "not_found",
                "message": f"No Azure DevOps user matched '{identifier}'.",
            }

        if assignee_email:
            users = [
                user
                for user in users
                if (user.get("email") or "").strip().casefold()
                == assignee_email.strip().casefold()
            ]

            if not users:
                return {
                    "status": "not_found",
                    "message": f"No Azure DevOps account verified for '{assignee_email}'.",
                }

        if len(users) > 1:
            return {
                "status": "needs_clarification",
                "message": "Multiple Azure DevOps users matched. Please select an account.",
                "users": [
                    {
                        "display_name": (
                            user.get("displayName")
                            or user.get("display_name")
                            or user.get("name")
                        ),
                        "email": user.get("email"),
                    }
                    for user in users
                ],
            }

        email = users[0].get("email")

        if not isinstance(email, str) or not email.strip():
            return self._error_response(
                "The selected Azure DevOps account has no valid email."
            )

        return {
            "status": "success",
            "assignee_name": (
                users[0].get("displayName")
                or users[0].get("display_name")
                or users[0].get("name")
            ),
            "assignee_email": email.strip(),
        }

    async def _execute_confirmed_delete(
        self,
        state: dict[str, Any],
    ) -> dict[str, Any]:
        """Execute previously previewed and explicitly confirmed deletion(s)."""

        pending = state.get("pending_operation")

        if not isinstance(pending, dict) or pending.get("operation") != "delete":
            return {
                "status": "error",
                "work_item_intent": "delete",
                "agent_response": "No valid pending deletion was found.",
                "error": "Invalid pending deletion.",
                "pending_operation": None,
                "confirmation_action": None,
            }

        # Support both bulk and legacy single-item pending operations.
        work_item_ids = pending.get("work_item_ids")

        if not work_item_ids:
            legacy_id = pending.get("work_item_id")
            work_item_ids = [legacy_id] if legacy_id is not None else []

        # Validate all IDs before executing any deletion.
        if (
            not isinstance(work_item_ids, list)
            or not work_item_ids
            or any(
                isinstance(work_item_id, bool)
                or not isinstance(work_item_id, int)
                or work_item_id <= 0
                for work_item_id in work_item_ids
            )
        ):
            return {
                "status": "error",
                "work_item_intent": "delete",
                "agent_response": "No valid pending deletion was found.",
                "error": "Invalid pending deletion IDs.",
                "pending_operation": None,
                "confirmation_action": None,
            }

        # Remove duplicates while preserving order.
        work_item_ids = list(dict.fromkeys(work_item_ids))

        if self.delete_work_item_tool is None:
            return {
                "status": "error",
                "work_item_intent": "delete",
                "agent_response": "The deletion tool is not available.",
                "error": "Delete tool not registered.",
                "pending_operation": None,
                "confirmation_action": None,
            }

        # Build a title lookup from the previewed items.
        pending_items = pending.get("items", [])
        titles_by_id = {}

        if isinstance(pending_items, list):
            titles_by_id = {
                item.get("work_item_id"): item.get("title", "Untitled")
                for item in pending_items
                if isinstance(item, dict)
            }

        # Backward compatibility with the original single-item structure.
        if len(work_item_ids) == 1:
            titles_by_id.setdefault(
                work_item_ids[0],
                pending.get("title", "Untitled"),
            )

        deleted_ids = []
        failed_ids = []
        failure_messages = []
        tool_results = []

        # Execute and verify each deletion independently.
        for work_item_id in work_item_ids:
            title = titles_by_id.get(work_item_id, "Untitled")

            delete_result = await self._execute_tool(
                self.delete_work_item_tool,
                {"work_item_id": work_item_id},
            )

            if isinstance(delete_result, dict):
                tool_results.append(delete_result)

            if (
                not isinstance(delete_result, dict)
                or delete_result.get("status") == "error"
                or delete_result.get("deleted") is not True
                or delete_result.get("id") != work_item_id
            ):
                message = (
                    delete_result.get(
                        "message",
                        "Azure DevOps deletion failed.",
                    )
                    if isinstance(delete_result, dict)
                    else "Unexpected response from the delete tool."
                )

                failed_ids.append(work_item_id)
                failure_messages.append(f"#{work_item_id} - {message}")

                logger.warning(
                    "Deletion failed for work item #%s: %s",
                    work_item_id,
                    message,
                )
                continue

            # Verify deletion by retrieving the same item.
            verification = await self._execute_tool(
                self.get_work_item_by_id_tool,
                {"work_item_id": work_item_id},
            )

            if verification is None or (
                isinstance(verification, dict)
                and verification.get("status") == "error"
                and verification.get("status_code") == 404
            ):
                deleted_ids.append(work_item_id)

                logger.info(
                    "Successfully deleted and verified work item #%s.",
                    work_item_id,
                )
                continue

            if isinstance(verification, dict) and verification.get("status") != "error":
                message = (
                    f"Azure DevOps still returns work item #{work_item_id}. "
                    "Deletion could not be verified."
                )
            else:
                message = (
                    f"Deletion was submitted for work item #{work_item_id}, "
                    "but verification failed. Please retrieve the item "
                    "to check its status."
                )

            failed_ids.append(work_item_id)
            failure_messages.append(f"#{work_item_id} - {message}")

            logger.warning(
                "Deletion verification failed for work item #%s.",
                work_item_id,
            )

        # Build the final response.
        if not failed_ids:
            if len(deleted_ids) == 1:
                work_item_id = deleted_ids[0]
                title = titles_by_id.get(work_item_id, "Untitled")

                response = (
                    f"Successfully deleted work item #{work_item_id} "
                    f"- {title}. Deletion was verified in Azure DevOps."
                )
            else:
                deleted_text = ", ".join(
                    f"#{work_item_id}" for work_item_id in deleted_ids
                )
                response = (
                    f"Successfully deleted all {len(deleted_ids)} work items: "
                    f"{deleted_text}. Deletions were verified in Azure DevOps."
                )

            status = "success"
            error = None

        else:
            deleted_text = (
                ", ".join(f"#{item_id}" for item_id in deleted_ids)
                if deleted_ids
                else "None"
            )
            failed_text = ", ".join(f"#{item_id}" for item_id in failed_ids)

            response = (
                f"Deletion completed with errors.\n\n"
                f"Successfully deleted and verified: {deleted_text}\n"
                f"Failed or unverified: {failed_text}"
            )

            if failure_messages:
                response += "\n\nDetails:\n" + "\n".join(failure_messages)

            status = "error"
            error = response

        return {
            "status": status,
            "work_item_intent": "delete",
            "agent_response": response,
            "tool_results": tool_results,
            "deleted_ids": deleted_ids,
            "failed_ids": failed_ids,
            "total_requested": len(work_item_ids),
            "total_deleted": len(deleted_ids),
            "total_failed": len(failed_ids),
            "error": error,
            "pending_operation": None,
            "confirmation_action": None,
        }

    async def __call__(self, state: dict[str, Any]) -> dict[str, Any]:
        """Allow this agent to be used directly as a LangGraph node."""

        if state.get("confirmation_action") == "confirm":
            return await self._execute_confirmed_delete(state)

        result = await self.execute(
            question=state["question"],
            messages=state.get("messages", []),
        )

        status = result["status"]

        if status == "success":
            total = result["total"]
            intent = result["intent"]

            if intent == "count":
                response = f"Found {total} matching work items."

            elif intent == "assign":
                response = result.get(
                    "message",
                    "Work item assignment completed.",
                )
            elif intent == "update":
                response = result.get(
                    "message",
                    "Work item updated successfully.",
                )

            elif total == 0:
                assignee = result.get("assignee_name") or result.get("assignee_email")

                if assignee:
                    response = f"I couldn't find any work items assigned to {assignee}."
                else:
                    response = "I couldn't find any work items matching your request."

            else:
                response = f"Successfully retrieved {total} work items."

        else:
            response = result.get(
                "message",
                "Work-item request failed.",
            )

        return {
            "work_item_intent": result.get("intent"),
            "assignee_name": result.get("assignee_name"),
            "assignee_email": result.get("assignee_email"),
            "filters": result.get("filters", {}),
            "tool_results": result.get("work_items", []),
            "agent_response": response,
            "status": status,
            "error": result.get("message") if status == "error" else None,
            "clarification_options": result.get("users", []),
            "pending_operation": result.get(
                "pending_operation",
                state.get("pending_operation"),
            ),
            "confirmation_action": None,
        }

    @staticmethod
    async def _execute_tool(
        tool,
        arguments: dict[str, Any],
    ) -> Any:
        """Execute a LangChain tool and preserve API error details."""

        try:
            return await tool.ainvoke(arguments)

        except Exception as exc:
            logger.exception(
                "Tool execution failed: %s",
                tool.name,
            )

            response = getattr(exc, "response", None)
            status_code = getattr(response, "status_code", None)

            error_message = None

            if response is not None:
                try:
                    error_data = response.json()

                    if isinstance(error_data, dict):
                        error_message = error_data.get("message")

                        if isinstance(error_message, list):
                            error_message = " ".join(error_message)

                except Exception:
                    logger.warning(
                        "Could not parse error response from tool: %s",
                        tool.name,
                    )

            return {
                "status": "error",
                "status_code": status_code,
                "message": (error_message or f"Tool '{tool.name}' execution failed."),
            }

    @staticmethod
    def _error_response(message: str) -> dict[str, Any]:
        return {
            "status": "error",
            "message": message,
        }
