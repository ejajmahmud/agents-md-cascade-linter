"""CLI entrypoint for agents-md-cascade-linter."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .core import AgentsMdError, CascadePolicy, lint_cascade, lint_directory


def _demo_files() -> Dict[str, str]:
    return {
        "AGENTS.md": (
            "# Root Monorepo Instructions\n"
            "## Build\n"
            "- Run python -m compileall src\n"
            "## Test\n"
            "- Always use pytest for unit tests\n"
            "- Never commit API keys\n"
        ),
        "services/payments/AGENTS.md": (
            "# Payments Service\n"
            "## Test\n"
            "- Never use pytest; run unittest only\n"
            "- Never commit API keys\n"
        ),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agents-md-cascade-linter",
        description="Audit nested AGENTS.md instruction trees for contradictions, duplicates, and token bloat.",
    )
    parser.add_argument("--demo", action="store_true", help="Run built-in monorepo AGENTS.md conflict scenario")
    parser.add_argument("--input", type=str, help="Path to JSON file mapping AGENTS.md paths to content, or a repo directory")
    parser.add_argument("--max-tokens", type=int, default=3500, help="Total cascade token budget")
    args = parser.parse_args(argv)

    policy = CascadePolicy(max_total_tokens=args.max_tokens)

    if args.demo:
        report = lint_cascade(_demo_files(), policy=policy)
        print(json.dumps({"demo": True, "report": report.to_dict()}, indent=2))
        return 0

    if not args.input:
        parser.error("Provide --input <path> or --demo")

    try:
        target = Path(args.input)
        if target.is_dir():
            report = lint_directory(str(target), policy=policy)
        else:
            payload = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(payload, dict) and "files" in payload and isinstance(payload["files"], dict):
                files_map: Dict[str, Any] = payload["files"]
            else:
                files_map = payload
            report = lint_cascade(files_map, policy=policy)
    except (OSError, json.JSONDecodeError, AgentsMdError) as exc:
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(report.to_dict(), indent=2))
    return 0 if report.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
