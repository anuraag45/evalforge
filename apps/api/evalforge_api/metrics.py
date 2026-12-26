import re
import unicodedata
import math
from collections import Counter
from statistics import mean, median
import json
from jsonschema import Draft202012Validator, SchemaError

VERSION = "1.1"
JUDGES = (
    "answer_relevance",
    "groundedness",
    "reference_consistency",
    "context_utilization",
    "response_completeness",
    "task_completion",
)
METRICS = (
    "exact_match",
    "normalized_exact_match",
    "token_f1",
    "json_schema",
    "recall_at_k",
    "mrr",
    "citation_precision",
    "citation_recall",
    "tool_accuracy",
    "latency_ms",
    "tokens",
    "cost",
) + JUDGES


METRIC_INPUTS = {
    "exact_match": ["reference_answer or expected_output", "content"],
    "normalized_exact_match": ["reference_answer or expected_output", "content"],
    "token_f1": ["reference_answer or expected_output", "content"],
    "json_schema": ["json_schema", "content"],
    "recall_at_k": ["expected_document_ids", "retrieved_document_ids", "k"],
    "mrr": ["expected_document_ids", "retrieved_document_ids"],
    "citation_precision": ["contexts", "citations"],
    "citation_recall": ["expected_citations", "citations"],
    "tool_accuracy": ["expected_tool_calls", "tool_calls"],
    "latency_ms": ["latency_ms"],
    "tokens": ["tokens"],
    "cost": ["cost"],
    **{name: ["input", "content", "judge configuration"] for name in JUDGES},
}
METRIC_REGISTRY = {
    name: {
        "id": name,
        "version": VERSION,
        "required_inputs": METRIC_INPUTS[name],
        "method": "rubric_judge" if name in JUDGES else "deterministic",
        "range": [0, None if name in ("latency_ms", "tokens", "cost") else 1],
        "direction": "lower" if name in ("latency_ms", "tokens", "cost") else "higher",
        "unavailable": "null with evidence reason",
        "aggregation": "mean, median, nearest-rank p95",
    }
    for name in METRICS
}


def normalize(s):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", s).casefold()))


def f1(a, b):
    a, b = Counter(normalize(a).split()), Counter(normalize(b).split())
    if not a or not b:
        return float(a == b)
    return 2 * sum((a & b).values()) / (sum(a.values()) + sum(b.values()))


def maximum_tool_matches(expected, observed):
    """Augment one alternating path at a time, without recursive depth limits."""
    from collections import deque

    def compatible(want, got):
        arguments = got.get("arguments", {})
        return want.get("name") == got.get("name") and all(
            key in arguments and arguments[key] == value for key, value in want.get("arguments", {}).items()
        )

    owner = {}
    for start in range(len(expected)):
        queue = deque([start])
        parent = {start: None}
        while queue:
            left = queue.popleft()
            for right, got in enumerate(observed):
                if not compatible(expected[left], got):
                    continue
                if right not in owner:
                    # Flip the whole path back to the newly matched expectation.
                    while True:
                        owner[right] = left
                        if parent[left] is None:
                            break
                        left, right = parent[left]
                    queue.clear()
                    break
                previous = owner[right]
                if previous not in parent:
                    parent[previous] = (left, right)
                    queue.append(previous)
    return len(owner)


def score(metric, case, response, k=5):
    output = response.get("content")
    ref = case.get("reference_answer", case.get("expected_output"))
    expected = case.get("expected_document_ids")
    retrieved = response.get("retrieved_document_ids")
    citations = response.get("citations")
    expected_citations = case.get("expected_citations")
    observed_tools = response.get("tool_calls")
    expected_tools = case.get("expected_tool_calls")
    value, evidence = None, {}
    if (
        metric in ("exact_match", "normalized_exact_match", "token_f1")
        and isinstance(ref, str)
        and isinstance(output, str)
    ):
        value = {
            "exact_match": lambda: float(ref == output),
            "normalized_exact_match": lambda: float(normalize(ref) == normalize(output)),
            "token_f1": lambda: f1(ref, output),
        }[metric]()
    elif metric == "json_schema" and case.get("json_schema") is not None and isinstance(output, str):
        try:
            validator = Draft202012Validator(case["json_schema"])
            errors = list(validator.iter_errors(json.loads(output)))
            value, evidence = float(not errors), {"errors": [e.message[:200] for e in errors[:5]]}
        except SchemaError:
            value, evidence = None, {"reason": "invalid schema"}
        except (ValueError, TypeError):
            value, evidence = 0.0, {"reason": "invalid JSON"}
    elif metric in ("recall_at_k", "mrr") and expected and retrieved is not None:
        relevant = set(expected)
        value = (
            len(relevant.intersection(retrieved[:k])) / len(relevant)
            if metric == "recall_at_k"
            else next((1 / i for i, x in enumerate(retrieved, 1) if x in relevant), 0.0)
        )
        evidence = {"missing": sorted(relevant - set(retrieved[:k])), "k": k}
    elif metric == "citation_precision" and citations is not None and case.get("contexts") is not None:
        valid = {item["id"] for item in case["contexts"]}
        value = len(set(citations) & valid) / len(set(citations)) if citations else None
        evidence = {"invalid": sorted(set(citations) - valid)}
    elif metric == "citation_recall" and expected_citations and citations is not None:
        value = len(set(expected_citations) & set(citations)) / len(set(expected_citations))
    elif metric == "tool_accuracy" and expected_tools is not None and observed_tools is not None:
        matches = maximum_tool_matches(expected_tools, observed_tools)
        value = matches / max(len(expected_tools), len(observed_tools), 1) if expected_tools or observed_tools else 1.0
        evidence = {"missing": len(expected_tools) - matches, "unexpected": len(observed_tools) - matches}
    elif metric in ("latency_ms", "tokens", "cost"):
        value = response.get(metric)
    if value is None:
        evidence.setdefault("reason", "required evidence unavailable")
    return value, evidence


def aggregate(values):
    values = sorted(v for v in values if v is not None and math.isfinite(v))
    if not values:
        return {"count": 0, "mean": None, "median": None, "p95": None, "sum": None, "distribution": []}
    return {
        "count": len(values),
        "mean": mean(values),
        "median": median(values),
        "p95": values[math.ceil(0.95 * len(values)) - 1],
        "sum": sum(values),
        "distribution": values,
    }


def regression(baseline, candidate, thresholds):
    checks = []
    for key, limit in thresholds.items():
        metric, statistic, relation = {
            "minimum_exact_match": ("exact_match", "mean", "min"),
            "maximum_quality_drop": ("exact_match", "mean", "drop"),
            "maximum_p95_latency_ms": ("latency_ms", "p95", "max"),
            "maximum_estimated_cost_per_case": ("cost", "mean", "max"),
            "minimum_json_schema_success_rate": ("json_schema", "mean", "min"),
        }[key]
        b = baseline.get(metric, {}).get(statistic)
        c = candidate.get(metric, {}).get(statistic)
        value = b - c if relation == "drop" and b is not None and c is not None else c if relation != "drop" else None
        passed = None if value is None else value >= limit if relation == "min" else value <= limit
        checks.append(
            {
                "threshold": key,
                "limit": limit,
                "actual": value,
                "baseline": b,
                "candidate": c,
                "status": "INCONCLUSIVE" if passed is None else "PASS" if passed else "FAIL",
                "explanation": "Required measurements are unavailable"
                if passed is None
                else f"Measured {value:.6g} meets threshold {limit:.6g}"
                if passed
                else f"Measured {value:.6g} violates threshold {limit:.6g}",
            }
        )
    outcome = (
        "FAIL"
        if any(c["status"] == "FAIL" for c in checks)
        else "INCONCLUSIVE"
        if not checks or any(c["status"] == "INCONCLUSIVE" for c in checks)
        else "PASS"
    )
    return {"status": outcome, "checks": checks}
