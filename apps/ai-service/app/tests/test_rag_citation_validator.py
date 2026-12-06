import pytest

from app.agents.rag.citation_validator import RAGCitationValidator


@pytest.fixture
def sources():
    return [
        {"source": "Source 1"},
        {"source": "Source 2"},
    ]


def test_valid_citations(sources):
    answer = "Annual leave is 18 days. [Source 1]"

    result = RAGCitationValidator.validate(answer, sources)

    assert result["is_valid"] is True
    assert result["invalid_source_numbers"] == []
    assert "[Source 1]" in result["answer"]


def test_invalid_citation_is_flagged(sources):
    answer = "Annual leave expires in March. [Source 5]"

    result = RAGCitationValidator.validate(answer, sources)

    assert result["is_valid"] is False
    assert result["invalid_source_numbers"] == [5]
    assert "[Unverified citation: Source 5]" in result["answer"]


def test_multiple_valid_citations(sources):
    answer = "The policies differ. [Source 1][Source 2]"

    result = RAGCitationValidator.validate(answer, sources)

    assert result["is_valid"] is True


def test_plural_citations_are_normalised(sources):
    answer = "Both documents support this. [Sources 1, 2]"

    result = RAGCitationValidator.validate(answer, sources)

    assert result["is_valid"] is True
    assert "[Source 1][Source 2]" in result["answer"]


def test_mixed_valid_and_invalid_citations(sources):
    answer = "The rule is stated here. [Source 1][Source 5]"

    result = RAGCitationValidator.validate(answer, sources)

    assert result["is_valid"] is False
    assert result["invalid_source_numbers"] == [5]
    assert "[Source 1]" in result["answer"]
    assert "[Unverified citation: Source 5]" in result["answer"]


def test_answer_without_citations(sources):
    answer = "The retrieved context does not contain enough information."

    result = RAGCitationValidator.validate(answer, sources)

    assert result["is_valid"] is True
    assert result["invalid_source_numbers"] == []


def test_duplicate_citations(sources):
    answer = "The policy says this. [Source 1][Source 1]"

    result = RAGCitationValidator.validate(answer, sources)

    assert result["is_valid"] is True
