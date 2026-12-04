import logging
from typing import Any, Literal

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from app.core.config import settings
from app.services.nestjs_client import nestjs_client

from app.agents.documents.prompts import DOCUMENTS_SYSTEM_PROMPT

logger = logging.getLogger(__name__)


class DocumentRequest(BaseModel):
    operation: Literal[
        "list",
        "find",
        "delete",
        "activate",
        "activate_previous",
    ] = Field(description="Requested document management operation.")

    document_reference: str | None = Field(
        default=None,
        description="Document filename or other identifying reference.",
    )
    document_type: str | None = Field(
        default=None,
        description="Document type filter, such as REQUIREMENTS, TTD, TECHNICAL_DESIGN or API_SPECIFICATION.",
    )

    current_only: bool = Field(
        default=False,
        description="True when the user requests only currently active document versions.",
    )


class DocumentsAgent:
    """Handles project document management through the NestJS API."""

    def __init__(self, llm=None, client=None):
        self.llm = llm or ChatOpenAI(
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            use_responses_api=True,
        )

        self.client = client or nestjs_client
        self.request_llm = self.llm.with_structured_output(DocumentRequest)

    async def execute(
        self,
        question: str,
        project_id: str,
        pending_operation: dict | None = None,
        confirmation_action: str | None = None,
    ) -> dict[str, Any]:

        if not isinstance(project_id, str) or not project_id.strip():
            return self._result(
                "needs_clarification",
                "Please select a project before managing documents.",
            )

        project_id = project_id.strip()

        # A confirmed deletion must use the previously validated operation.
        if (
            isinstance(pending_operation, dict)
            and pending_operation.get("operation") == "delete_document"
            and confirmation_action == "confirm"
        ):
            return await self._confirm_delete(
                pending_operation,
                project_id,
            )

        request = await self.request_llm.ainvoke(
            [
                SystemMessage(content=DOCUMENTS_SYSTEM_PROMPT),
                HumanMessage(content=question.strip()),
            ]
        )

        documents = await self.client.get_project_documents(project_id)

        if not isinstance(documents, list):
            return self._result(
                "error",
                "The project document list could not be retrieved.",
            )

        operation = request.operation
        reference = (
            request.document_reference.strip() if request.document_reference else None
        )

        if operation == "list":
            filtered_documents = documents

            if request.document_type:
                requested_type = request.document_type.strip().upper()

                filtered_documents = [
                    document
                    for document in filtered_documents
                    if str(document.get("documentType", "")).upper() == requested_type
                ]

            if request.current_only:
                filtered_documents = [
                    document
                    for document in filtered_documents
                    if document.get("isCurrent") is True
                ]

            return self._list_documents(filtered_documents)

        if operation == "find":
            if not reference:
                return self._result(
                    "needs_clarification",
                    "Please provide the document filename you want to find.",
                )

            matches = self._find_documents(documents, reference)
            return self._document_matches(matches, reference)

        if operation == "delete":
            if not reference:
                return self._result(
                    "needs_clarification",
                    "Please specify the document you want to delete.",
                )

            matches = self._find_documents(documents, reference)

            if len(matches) == 0:
                return self._result(
                    "not_found",
                    f"No document matched '{reference}'.",
                )

            if len(matches) > 1:
                return self._document_matches(matches, reference)

            document = matches[0]

            document_id = document.get("documentId")
            if not document_id:
                return self._result(
                    "error",
                    "The selected document has no valid document ID.",
                )

            return {
                "status": "needs_confirmation",
                "agent_response": (
                    f"Please confirm deletion of "
                    f"'{document.get('fileName', reference)}'. "
                    f"Document ID: {document_id}. "
                    "Reply YES to confirm or NO to cancel. "
                    "No changes have been made."
                ),
                "pending_operation": {
                    "operation": "delete_document",
                    "document_id": document_id,
                    "file_name": document.get("fileName", reference),
                    "project_id": project_id,
                },
            }

        if operation in ("activate", "activate_previous"):
            if not reference:
                return self._result(
                    "needs_clarification",
                    "Please specify the document whose version you want to activate.",
                )

            matches = self._find_documents(documents, reference)

            if not matches:
                return self._result(
                    "not_found",
                    f"No document matched '{reference}'.",
                )

            if operation == "activate_previous":
                target = self._previous_version(matches, documents)

                if target is None:
                    return self._result(
                        "not_found",
                        f"No previous indexed version was found for '{reference}'.",
                    )
            else:
                if len(matches) > 1:
                    return self._document_matches(matches, reference)

                target = matches[0]

            document_id = target.get("documentId")

            if not document_id:
                return self._result(
                    "error",
                    "The selected document version has no document ID.",
                )

            if target.get("status") != "indexed":
                return self._result(
                    "unsupported",
                    "Only successfully indexed document versions can be activated.",
                )

            if target.get("isCurrent"):
                return self._result(
                    "success",
                    f"'{target.get('fileName')}' version "
                    f"{target.get('version')} is already active.",
                )

            result = await self.client.activate_document_version(document_id)

            return self._result(
                "success",
                (
                    f"Activated '{target.get('fileName')}' "
                    f"version {target.get('version')}."
                ),
                tool_results=[result],
            )

        return self._result(
            "unsupported",
            "That document operation is not currently supported.",
        )

    async def _confirm_delete(
        self,
        pending: dict,
        project_id: str,
    ) -> dict[str, Any]:

        document_id = pending.get("document_id")
        pending_project_id = pending.get("project_id")

        # Validate the pending operation again before calling the API.
        if pending_project_id != project_id:
            return self._result(
                "error",
                "The pending deletion does not match the current project.",
            )

        if not isinstance(document_id, str) or not document_id.strip():
            return self._result(
                "error",
                "The pending document ID is invalid.",
            )

        result = await self.client.delete_document(
            document_id=document_id,
            project_id=project_id,
        )

        return self._result(
            "success",
            (
                f"Document '{pending.get('file_name', document_id)}' "
                "was successfully deleted."
            ),
            tool_results=[result],
            pending_operation=None,
        )

    @staticmethod
    def _find_documents(
        documents: list[dict],
        reference: str,
    ) -> list[dict]:

        return [
            document
            for document in documents
            if str(document.get("fileName", "")).casefold() == reference.casefold()
        ]

    @staticmethod
    def _previous_version(
        matches: list[dict],
        all_documents: list[dict],
    ) -> dict | None:

        current_documents = [
            document for document in matches if document.get("isCurrent") is True
        ]

        if len(current_documents) != 1:
            return None

        current = current_documents[0]
        group_id = current.get("documentGroupId")

        if not group_id:
            return None

        current_version = current.get("version")

        if not isinstance(current_version, int):
            return None

        previous_versions = [
            document
            for document in all_documents
            if document.get("documentGroupId") == group_id
            and document.get("status") == "indexed"
            and isinstance(document.get("version"), int)
            and document.get("version") < current_version
        ]

        if not previous_versions:
            return None

        return max(
            previous_versions,
            key=lambda document: document["version"],
        )

    @staticmethod
    def _list_documents(documents: list[dict]) -> dict:

        if not documents:
            return DocumentsAgent._result(
                "success",
                "There are no documents uploaded to this project.",
                tool_results=[],
            )

        lines = []

        for document in documents:
            lines.append(
                f"- {document.get('fileName', 'Unknown')} "
                f"(version {document.get('version', 'Unknown')}, "
                f"status: {document.get('status', 'Unknown')}, "
                f"current: {document.get('isCurrent', False)})"
            )

        return DocumentsAgent._result(
            "success",
            f"Found {len(documents)} document version(s):\n" + "\n".join(lines),
            tool_results=documents,
        )

    @staticmethod
    def _document_matches(
        matches: list[dict],
        reference: str,
    ) -> dict:

        if not matches:
            return DocumentsAgent._result(
                "not_found",
                f"No document matched '{reference}'.",
            )

        lines = [
            (
                f"- {document.get('fileName')} "
                f"(version {document.get('version')}, "
                f"status: {document.get('status')}, "
                f"current: {document.get('isCurrent')}, "
                f"ID: {document.get('documentId')})"
            )
            for document in matches
        ]

        return DocumentsAgent._result(
            "success",
            f"Found {len(matches)} matching document version(s):\n" + "\n".join(lines),
            tool_results=matches,
        )

    @staticmethod
    def _result(
        status: str,
        message: str,
        tool_results: list | None = None,
        pending_operation: dict | None = None,
    ) -> dict:

        return {
            "status": status,
            "agent_response": message,
            "tool_results": tool_results or [],
            "pending_operation": pending_operation,
            "error": message if status == "error" else None,
            "clarification_options": [],
        }

    async def __call__(self, state: dict[str, Any]) -> dict[str, Any]:

        result = await self.execute(
            question=state.get("question", ""),
            project_id=state.get("project_id", ""),
            pending_operation=state.get("pending_operation"),
            confirmation_action=state.get("confirmation_action"),
        )

        return result
