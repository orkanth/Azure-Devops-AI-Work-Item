from pydantic import BaseModel, Field


class DocumentQuestionRequest(BaseModel):
    question: str = Field(
        ...,
        min_length=1,
        description="Question to ask about the documents.",
    )

    project_id: str = Field(
        ...,
        min_length=1,
        description="Project ID.",
    )

    limit: int = Field(
        default=5,
        ge=1,
        le=50,
        description="Maximum number of chunks to retrieve.",
    )

    document_reference: str | None = None
