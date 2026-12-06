from typing import Literal

from pydantic import BaseModel, Field

EvidenceStatus = Literal[
    "SUPPORTED",
    "PARTIALLY_SUPPORTED",
    "UNSUPPORTED",
    "CONTRADICTED",
]

OverallEvidenceStatus = Literal[
    "SUPPORTED",
    "PARTIALLY_SUPPORTED",
    "UNSUPPORTED",
    "CONTRADICTED",
    "NO_CLAIMS",
]


class ClaimVerification(BaseModel):
    """Verification result for an individual factual claim."""

    claim: str = Field(
        min_length=1,
        description="A factual claim extracted from the generated answer.",
    )

    citation_numbers: list[int] = Field(
        default_factory=list,
        description="Source numbers cited for this claim.",
    )

    status: EvidenceStatus = Field(
        description="Whether the cited evidence supports the claim.",
    )

    reason: str = Field(
        min_length=1,
        description="Explanation of the verification result.",
    )


class RAGVerificationResult(BaseModel):
    """Structured evidence verification result for a RAG answer."""

    claims: list[ClaimVerification] = Field(
        default_factory=list,
        description="Individual factual claims and their verification results.",
    )

    overall_status: OverallEvidenceStatus = Field(
        description="Overall evidence support for the generated answer.",
    )
