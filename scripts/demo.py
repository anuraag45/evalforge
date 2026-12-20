"""Create a real offline demo and execute the same API used by the SDK."""

import argparse
import json
import time
import httpx


def seed(url, email, password):
    with httpx.Client(base_url=url, timeout=60) as c:

        def request(method, path, body=None):
            res = c.request(method, "/api/v1" + path, json=body)
            res.raise_for_status()
            return res.json()

        login = c.post(
            "/api/v1/auth/login", json={"email": email, "password": password}
        )
        if login.status_code == 401:
            auth = request(
                "POST", "/auth/register", {"email": email, "password": password}
            )
        else:
            login.raise_for_status()
            auth = login.json()
        c.headers["Authorization"] = "Bearer " + auth["token"]
        workspace = request("GET", "/workspaces")["items"][0]
        projects = request("GET", "/workspaces/" + workspace["id"] + "/projects")[
            "items"
        ]
        project = next(
            (p for p in projects if p["name"] == "Evaluation lab"), projects[0]
        )
        prefix = "/projects/" + project["id"]

        def get(path):
            return request("GET", prefix + path)

        def post(path, body):
            return request("POST", prefix + path, body)

        dataset = post("/datasets", {"name": "Support knowledge base · simulated"})
        cases = []
        facts = [
            ("refund window", "30 days"),
            ("shipping", "3 business days"),
            ("warranty", "12 months"),
            ("support hours", "9 AM to 5 PM"),
            ("return shipping", "prepaid"),
            ("account deletion", "7 days"),
            ("data retention", "90 days"),
            ("cancellation", "24 hours"),
        ]
        for n in range(80):
            topic, answer = facts[n % len(facts)]
            doc = f"policy-{n % len(facts):02}"
            cases.append(
                {
                    "id": f"support-{n:03}",
                    "input": f"What is the {topic} policy? (scenario {n + 1})",
                    "reference_answer": answer,
                    "contexts": [{"id": doc, "text": f"Our {topic} is {answer}."}],
                    "expected_document_ids": [doc],
                    "expected_citations": [doc],
                    "tags": ["support", topic],
                }
            )
        version = post(
            "/datasets/" + dataset["id"] + "/import",
            {"format": "jsonl", "content": "\n".join(map(json.dumps, cases))},
        )
        prompt = post("/prompts", {"name": "Evidence-first support"})
        prompts = [
            post(
                "/prompts/" + prompt["id"] + "/versions",
                {
                    "system": s,
                    "template": "Question: {{question}}\nContext: {{context}}",
                },
            )
            for s in [
                "Answer only from evidence.",
                "Answer concisely using the reference documents.",
            ]
        ]
        providers = [
            post(
                "/providers",
                {
                    "name": name,
                    "kind": "fixture",
                    "model": model,
                    "input_price": a,
                    "output_price": b,
                },
            )
            for name, model, a, b in [
                ("Precision fixture", "fixture-precise", 1, 3),
                ("Economy fixture", "fixture-economy", 0.3, 0.8),
            ]
        ]
        run_ids = []
        for i, p in enumerate(providers):
            run = post(
                "/runs",
                {
                    "name": p["name"],
                    "dataset_version_id": version["id"],
                    "provider_id": p["id"],
                    "prompt_version_id": prompts[i]["id"],
                    "metrics": [
                        "exact_match",
                        "normalized_exact_match",
                        "token_f1",
                        "recall_at_k",
                        "mrr",
                        "citation_precision",
                        "citation_recall",
                        "latency_ms",
                        "tokens",
                        "cost",
                    ],
                    "max_requests": 200,
                },
            )
            run_ids.append(run["id"])
        for id in run_ids:
            deadline = time.monotonic() + 180
            while True:
                run = get("/runs/" + id)
                if run["status"] in (
                    "COMPLETED",
                    "COMPLETED_WITH_ERRORS",
                    "FAILED",
                    "CANCELLED",
                ):
                    if run["status"] != "COMPLETED":
                        raise RuntimeError(run)
                    print(
                        run["name"],
                        run["status"],
                        run["metrics"]["exact_match"]["mean"],
                    )
                    break
                if time.monotonic() > deadline:
                    raise TimeoutError(id)
                time.sleep(1)
        baseline = post(
            "/baselines", {"name": "Approved precision", "run_id": run_ids[0]}
        )
        policy = post(
            "/policies",
            {
                "name": "Release quality gate",
                "minimum_exact_match": 0.8,
                "maximum_quality_drop": 0.05,
            },
        )
        gates = [
            post(
                "/regressions",
                {
                    "baseline_id": baseline["id"],
                    "policy_id": policy["id"],
                    "candidate_id": id,
                },
            )
            for id in run_ids
        ]
        assert [g["report"]["status"] for g in gates] == ["PASS", "FAIL"]
        for name, docs, answer, citations in [
            (
                "Correct retrieval, wrong answer",
                [{"id": "policy-00", "rank": 1}],
                "15 days",
                ["policy-00"],
            ),
            (
                "Missing evidence",
                [{"id": "policy-01", "rank": 1}],
                "30 days",
                ["invented"],
            ),
        ]:
            post(
                "/traces",
                {
                    "name": name,
                    "kind": "rag",
                    "data": {
                        "question": "Refund window?",
                        "contexts": [{"id": "policy-00", "text": "30 days"}],
                        "retrieved_documents": docs,
                        "expected_relevant_documents": ["policy-00"],
                        "expected_citations": ["policy-00"],
                        "reference_answer": "30 days",
                        "answer": answer,
                        "citations": citations,
                    },
                },
            )
        post(
            "/traces",
            {
                "name": "Refund support agent · simulated",
                "kind": "agent",
                "data": {"task": "Check refund eligibility", "simulated": True},
                "spans": [
                    {
                        "id": id,
                        "parent_id": parent,
                        "name": name,
                        "kind": kind,
                        "started_at": "2026-01-01T00:00:00Z",
                        "ended_at": "2026-01-01T00:00:01Z",
                        "duration_ms": duration,
                        "tokens": tokens,
                        "arguments": args,
                    }
                    for id, parent, name, kind, duration, tokens, args in [
                        ("root", None, "Refund assistant", "agent", 1000, 0, {}),
                        (
                            "lookup",
                            "root",
                            "lookup_order",
                            "tool",
                            240,
                            0,
                            {"order_id": "demo-100"},
                        ),
                        ("llm", "root", "Answer generation", "llm", 520, 120, {}),
                    ]
                ],
            },
        )
        print("Regression:", [g["report"]["status"] for g in gates])
        return {
            "project_id": project["id"],
            "runs": run_ids,
            "baseline_id": baseline["id"],
            "policy_id": policy["id"],
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:18090")
    parser.add_argument("--email", default="demo@evalforge.local")
    parser.add_argument("--password", default="EvalForge-demo-local-2026")
    args = parser.parse_args()
    print(json.dumps(seed(args.url, args.email, args.password), indent=2))
