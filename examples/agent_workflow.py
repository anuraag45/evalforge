"""Instrument a deterministic two-tool workflow and submit its execution trace."""

import os
import time
from datetime import datetime, timezone
from evalforge import EvalForgeClient


def now():
    return datetime.now(timezone.utc).isoformat()


def record(id, parent, name, fn, args):
    start = now()
    tick = time.perf_counter()
    output = fn(**args)
    return output, {
        "id": id,
        "parent_id": parent,
        "name": name,
        "kind": "tool",
        "started_at": start,
        "ended_at": now(),
        "duration_ms": (time.perf_counter() - tick) * 1000,
        "arguments": args,
    }


def lookup_order(order_id):
    return {"id": order_id, "days_since_purchase": 12}


def check_eligibility(days):
    return days <= 30


def workflow():
    start = now()
    tick = time.perf_counter()
    order, lookup = record(
        "lookup", "root", "lookup_order", lookup_order, {"order_id": "demo-100"}
    )
    eligible, check = record(
        "check",
        "root",
        "check_eligibility",
        check_eligibility,
        {"days": order["days_since_purchase"]},
    )
    root = {
        "id": "root",
        "name": "Refund agent",
        "kind": "agent",
        "started_at": start,
        "ended_at": now(),
        "duration_ms": (time.perf_counter() - tick) * 1000,
    }
    return {
        "name": "Refund agent workflow",
        "kind": "agent",
        "data": {
            "task": "Determine refund eligibility",
            "task_completed": eligible,
            "expected_tool_calls": [
                {"name": "lookup_order", "arguments": {"order_id": "demo-100"}},
                {"name": "check_eligibility", "arguments": {"days": 12}},
            ],
        },
        "spans": [root, lookup, check],
    }


if __name__ == "__main__":
    with EvalForgeClient(
        os.getenv("EVALFORGE_URL", "http://localhost:18090"),
        os.environ["EVALFORGE_API_KEY"],
        os.environ["EVALFORGE_PROJECT_ID"],
    ) as c:
        print(c.submit_trace(workflow())["id"])
