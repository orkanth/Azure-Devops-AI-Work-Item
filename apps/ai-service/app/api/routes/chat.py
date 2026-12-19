from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

router = APIRouter()


class ChatRequest(BaseModel):
    question: str = Field(min_length=1)
    conversation_id: str | None = None
    provider: Literal["azure-devops", "jira"] | None = None
    project_id: str | None = None
    project_key: str | None = None


class ChatResponse(BaseModel):
    conversation_id: str
    status: str
    agent_response: str
    intent: str | None = None
    filters: dict = Field(default_factory=dict)
    tool_results: list = Field(default_factory=list)
    sources: list = Field(default_factory=list)

    citation_validation: dict | None = None
    evidence_verification: dict | None = None
    evidence_verification_error: str | None = None

    clarification_options: list = Field(default_factory=list)
    error: str | None = None
    work_item_intent: str | None = None
    proposal: dict | None = None
    publish_id: str | None = None
    publishing_result: dict | None = None


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    http_request: Request,
):
    """Process a natural-language request."""

    try:
        service = http_request.app.state.chat_service

        authorization = http_request.headers.get("authorization")

        result = await service.chat(
            question=request.question,
            conversation_id=request.conversation_id,
            provider=request.provider,
            project_id=request.project_id,
            authorization=authorization,
        )

        return result

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="DevFlow AI could not process the request.",
        ) from exc
