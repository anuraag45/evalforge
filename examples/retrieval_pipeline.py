"""Small reproducible retrieval pipeline with a configurable top-k."""

import argparse
import json
import re
from collections import Counter

DOCUMENTS = [
    {"id": "refund", "text": "Refunds can be requested within 30 days."},
    {"id": "shipping", "text": "Shipping takes 3 business days."},
    {"id": "warranty", "text": "The warranty lasts 12 months."},
    {"id": "cancellation", "text": "Order cancellation is available within 24 hours."},
]


def tokens(text):
    return Counter(re.findall(r"\w+", text.casefold()))


def retrieve(question, k):
    q = tokens(question)
    ranked = sorted(
        DOCUMENTS, key=lambda d: (-sum((q & tokens(d["text"])).values()), d["id"])
    )
    return [{**doc, "rank": i} for i, doc in enumerate(ranked[:k], 1)]


def example(k):
    question = "What is the refund window?"
    documents = retrieve(question, k)
    return {
        "name": f"Lexical retrieval K={k}",
        "kind": "rag",
        "data": {
            "question": question,
            "retrieved_documents": documents,
            "answer": "30 days",
            "citations": ["refund"],
            "reference_answer": "30 days",
            "expected_relevant_documents": ["refund"],
            "expected_citations": ["refund"],
        },
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--k", type=int, default=2)
    print(json.dumps(example(p.parse_args().k), indent=2))
