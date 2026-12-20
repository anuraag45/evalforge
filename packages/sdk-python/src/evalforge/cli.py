import argparse
import json
import os
import sys
from pathlib import Path
from .client import EvalForgeClient, EvalForgeError


def main() -> int:
    parser = argparse.ArgumentParser(prog="evalforge")
    parser.add_argument(
        "--url", default=os.getenv("EVALFORGE_URL", "http://localhost:18090")
    )
    parser.add_argument("--project", default=os.getenv("EVALFORGE_PROJECT_ID"))
    parser.add_argument(
        "--json", action="store_true", help="Compact machine-readable output"
    )
    sub = parser.add_subparsers(dest="group", required=True)
    datasets = sub.add_parser("datasets").add_subparsers(dest="command", required=True)
    datasets.add_parser("list")
    p = datasets.add_parser("upload")
    p.add_argument("dataset_id")
    p.add_argument("file", type=Path)
    p.add_argument("--format", choices=["csv", "jsonl"], default="jsonl")
    experiments = sub.add_parser("experiments").add_subparsers(
        dest="command", required=True
    )
    p = experiments.add_parser("run")
    p.add_argument("configuration", type=Path)
    for cmd in ("status", "results", "wait"):
        p = experiments.add_parser(cmd)
        p.add_argument("run_id")
    p = (
        sub.add_parser("regression")
        .add_subparsers(dest="command", required=True)
        .add_parser("check")
    )
    p.add_argument("baseline_id")
    p.add_argument("policy_id")
    p.add_argument("candidate_id")
    p = sub.add_parser("export")
    p.add_argument("run_id")
    p.add_argument("--output", type=Path)
    args = parser.parse_args()
    secret = os.getenv("EVALFORGE_API_KEY")
    if not secret or not args.project:
        parser.error("Set EVALFORGE_API_KEY and EVALFORGE_PROJECT_ID")
    try:
        with EvalForgeClient(args.url, secret, args.project) as c:
            if args.group == "datasets":
                result = (
                    c.datasets.list()
                    if args.command == "list"
                    else c.datasets.upload(
                        args.dataset_id,
                        args.file.read_text(encoding="utf-8"),
                        args.format,
                    )
                )
            elif args.group == "experiments":
                if args.command == "run":
                    result = c.evaluations.start(
                        **json.loads(args.configuration.read_text())
                    )
                else:
                    result = getattr(c.evaluations, args.command)(args.run_id)
            elif args.group == "regression":
                result = c.regression(
                    args.baseline_id, args.policy_id, args.candidate_id
                )
                print(json.dumps(result, indent=None if args.json else 2))
                return 0 if result["report"]["status"] == "PASS" else 1
            else:
                result = c.evaluations.results(args.run_id)
                if args.output:
                    args.output.write_text(
                        json.dumps(result, indent=2), encoding="utf-8"
                    )
                    return 0
            print(json.dumps(result, indent=None if args.json else 2))
            return 0
    except (EvalForgeError, OSError, ValueError, TypeError) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
