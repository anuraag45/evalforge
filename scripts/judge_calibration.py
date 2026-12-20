"""Optional live-provider judge calibration against small human-labeled cases."""

import argparse
import json
from pathlib import Path
from evalforge_api.providers import judge
from evalforge_api.schemas import ProviderInput

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--kind", choices=["openai", "anthropic"], required=True)
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    settings = ProviderInput(
        name="judge calibration", kind=args.kind, model=args.model
    ).model_dump()
    results = []
    for line in (
        (Path(__file__).resolve().parent.parent / "examples" / "judge-labels.jsonl")
        .read_text()
        .splitlines()
    ):
        case = json.loads(line)
        score, evidence = judge(
            case["metric"], case, {"content": case["candidate"]}, settings
        )
        results.append(
            {
                "id": case["id"],
                "metric": case["metric"],
                "expected": case["expected"],
                "score": score,
                "disagrees": None
                if score is None
                else (abs(score - case["expected"]) > 0.25),
                "evidence": evidence,
            }
        )
    print(json.dumps(results, indent=2))
