import re


class RAGCitationValidator:
    """Validate LLM citations against the retrieved source references."""

    CITATION_PATTERN = re.compile(r"\[Source\s+(\d+)\]", re.IGNORECASE)

    PLURAL_CITATION_PATTERN = re.compile(
        r"\[Sources?\s+(\d+(?:\s*,\s*\d+)*)\]",
        re.IGNORECASE,
    )

    @classmethod
    def validate(
        cls,
        answer: str,
        sources: list[dict],
    ) -> dict:
        """Validate citations against the available retrieved sources."""

        if not answer:
            return {
                "answer": answer,
                "is_valid": True,
                "invalid_source_numbers": [],
            }

        # Normalise plural citations into individual markers.
        normalised_answer = cls.PLURAL_CITATION_PATTERN.sub(
            lambda match: "".join(
                f"[Source {number.strip()}]" for number in match.group(1).split(",")
            ),
            answer,
        )

        valid_source_numbers = {
            int(match.group(1))
            for source in sources
            if (
                match := re.fullmatch(
                    r"Source\s+(\d+)",
                    source.get("source", ""),
                    re.IGNORECASE,
                )
            )
        }

        cited_source_numbers = [
            int(match.group(1))
            for match in cls.CITATION_PATTERN.finditer(normalised_answer)
        ]

        invalid_source_numbers = sorted(
            set(cited_source_numbers) - valid_source_numbers
        )

        # Mark invalid references so they cannot be mistaken for
        # verified document citations in the frontend.
        validated_answer = cls.CITATION_PATTERN.sub(
            lambda match: (
                f"[Unverified citation: Source {match.group(1)}]"
                if int(match.group(1)) not in valid_source_numbers
                else match.group(0)
            ),
            normalised_answer,
        )

        return {
            "answer": validated_answer,
            "is_valid": not invalid_source_numbers,
            "invalid_source_numbers": invalid_source_numbers,
        }
