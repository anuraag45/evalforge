import pytest
from evalforge_api.metrics import score, f1, aggregate, regression
from evalforge_api.providers import render


@pytest.mark.parametrize(
    "left,right,expected",
    [("a b", "a c", 0.5), ("", "", 1), ("", "x", 0), ("a a b", "a b b", 2 / 3), ("Hello, WORLD!", "hello world", 1)],
)
def test_f1(left, right, expected):
    assert f1(left, right) == pytest.approx(expected)


@pytest.mark.parametrize(
    "metric,case,response,expected",
    [
        ("exact_match", {"reference_answer": "a"}, {"content": "a"}, 1),
        ("normalized_exact_match", {"reference_answer": "A!"}, {"content": "a"}, 1),
        ("exact_match", {}, {"content": "a"}, None),
        ("recall_at_k", {"expected_document_ids": ["a", "b"]}, {"retrieved_document_ids": ["b", "c"]}, 0.5),
        ("mrr", {"expected_document_ids": ["a"]}, {"retrieved_document_ids": ["b", "a"]}, 0.5),
        ("mrr", {"expected_document_ids": []}, {"retrieved_document_ids": []}, None),
        ("citation_precision", {"contexts": [{"id": "a"}]}, {"citations": ["a", "b"]}, 0.5),
        ("citation_recall", {"expected_citations": ["a", "b"]}, {"citations": ["a"]}, 0.5),
        (
            "tool_accuracy",
            {"expected_tool_calls": [{"name": "x", "arguments": {"a": 1}}]},
            {"tool_calls": [{"name": "x", "arguments": {"a": 1, "b": 2}}]},
            1,
        ),
        ("tool_accuracy", {"expected_tool_calls": []}, {"tool_calls": [{"name": "x"}]}, 0),
        ("json_schema", {"json_schema": {"type": "integer"}}, {"content": "42"}, 1),
        ("json_schema", {"json_schema": {"type": "integer"}}, {"content": "bad"}, 0),
        ("cost", {}, {"cost": 0.05}, 0.05),
    ],
)
def test_metrics(metric, case, response, expected):
    assert score(metric, case, response)[0] == expected


def test_aggregate():
    assert aggregate([None, 0, 1])["median"] == 0.5
    assert aggregate([None])["mean"] is None
    assert aggregate(list(range(1, 101)))["p95"] == 95


def test_regression():
    assert (
        regression({"exact_match": {"mean": 0.9}}, {"exact_match": {"mean": 0.7}}, {"maximum_quality_drop": 0.05})[
            "status"
        ]
        == "FAIL"
    )
    assert regression({}, {}, {"minimum_exact_match": 0.8})["status"] == "INCONCLUSIVE"
    assert regression({}, {"exact_match": {"mean": 0.9}}, {"minimum_exact_match": 0.8})["status"] == "PASS"


def test_render():
    assert render("{{question}}", {"question": "Hello"}) == "Hello"
    with pytest.raises(ValueError):
        render("{{absent}}", {})
