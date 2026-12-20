"""Exercise actual scoring and release checks on deliberately constructed answers."""
from evalforge_api.metrics import aggregate, regression, score


def evaluate(answers):
    values = []
    for index, (expected, actual) in enumerate(zip(["Paris", "Lima", "Tokyo"], answers, strict=True)):
        value, _ = score("exact_match", {"reference_answer": expected}, {"content": actual})
        if not value:
            print(f"Fixture {index}: expected {expected!r}, received {actual!r}")
        values.append(value)
    return {"exact_match": aggregate(values)}


if __name__ == "__main__":
    baseline = evaluate(["Paris", "Lima", "Tokyo"])
    candidate = evaluate(["Paris", "Rome", "Tokyo"])
    gate = regression(baseline, candidate, {"maximum_quality_drop": 0.05})
    print(gate)
    assert gate["status"] == "FAIL"
