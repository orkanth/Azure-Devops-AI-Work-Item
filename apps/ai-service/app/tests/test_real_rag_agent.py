import asyncio

from app.agents.rag.agent import RAGAgent


async def main():
    agent = RAGAgent()

    result = await agent.answer_question(
        question=(
            "What are the key responsibilities of the Senior AI Developer? "
            "Include AI development, MLOps, and cloud AI platform delivery."
        ),
        project_id="AzureDevOpsAI",
        limit=5,
    )

    print("\n========== RAG ANSWER ==========\n")
    print(result["answer"])

    print("\n========== SOURCES ==========\n")
    for source in result["sources"]:
        print(source)

    print("\nTotal retrieved chunks:", result["total_results"])

    print("\n========== CITATION VALIDATION ==========\n")
    print(result.get("citation_validation"))

    print("\n========== EVIDENCE VERIFICATION ==========\n")

    verification = result.get("evidence_verification")

    if verification:
        print("Overall status:", verification["overall_status"])

        for index, claim in enumerate(verification["claims"], start=1):
            print(f"\nClaim {index}: {claim['claim']}")
            print("Citations:", claim["citation_numbers"])
            print("Status:", claim["status"])
            print("Reason:", claim["reason"])
    else:
        print("Evidence verification unavailable.")

    if result.get("evidence_verification_error"):
        print("Verification error:", result["evidence_verification_error"])


if __name__ == "__main__":
    asyncio.run(main())
