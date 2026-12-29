"""Measures document search. Needs no API key.

python -m evals.retrieval
"""

from evals.questions import QUESTIONS
from restaurant.config import DOCUMENTS_DIR
from restaurant.knowledge import KnowledgeBase


def evaluate(knowledge_base: KnowledgeBase) -> dict:
    """Hit rate at 1 and 3, and mean reciprocal rank of the first correct page."""
    ranks = {}
    for question, expected in QUESTIONS:
        pages = [(hit["source"], hit["page"]) for hit in knowledge_base.search(question, limit=100)]
        ranks[question] = min(pages.index(page) for page in expected) + 1
    total = len(ranks)
    return {
        "hit@1": sum(rank == 1 for rank in ranks.values()) / total,
        "hit@3": sum(rank <= 3 for rank in ranks.values()) / total,
        "mrr": sum(1 / rank for rank in ranks.values()) / total,
        "missed": [question for question, rank in ranks.items() if rank > 3],
    }


def main() -> None:
    print(f"{len(QUESTIONS)} questions\n\n| Index | Hit@1 | Hit@3 | MRR |\n|---|---|---|---|")
    baseline = evaluate(KnowledgeBase(DOCUMENTS_DIR, split=lambda page: [page]))
    current = evaluate(KnowledgeBase(DOCUMENTS_DIR))
    for name, scores in (("Whole pages (baseline)", baseline), ("Passages (current)", current)):
        print(f"| {name} | {scores['hit@1']:.0%} | {scores['hit@3']:.0%} | {scores['mrr']:.2f} |")
    print("\nAnswer not in the top 3:", *current["missed"], sep="\n- ")


if __name__ == "__main__":
    main()
