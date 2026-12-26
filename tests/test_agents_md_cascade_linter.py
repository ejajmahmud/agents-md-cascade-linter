"""Unit tests for agents-md-cascade-linter."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from agents_md_cascade_linter import (
    AgentsMdError,
    CascadePolicy,
    lint_cascade,
    lint_directory,
)
from agents_md_cascade_linter.cli import main as cli_main


class TestAgentsMdCascadeLinter(unittest.TestCase):
    def test_clean_cascade_passes_with_full_score(self) -> None:
        files = {
            "AGENTS.md": "# Root\n## Build\n- Run make build\n## Test\n- Always use pytest\n",
            "packages/api/AGENTS.md": "# API\n## Lint\n- Run ruff check\n",
        }
        report = lint_cascade(files)
        self.assertTrue(report.valid)
        self.assertEqual(report.score, 100)
        self.assertEqual(report.missing_sections, [])

    def test_detects_polarity_contradiction_in_child(self) -> None:
        files = {
            "AGENTS.md": "# Root\n## Build\n- Run build.py\n## Test\n- Always use pytest for tests\n",
            "apps/web/AGENTS.md": "# Web\n## Test\n- Never use pytest in web package\n",
        }
        report = lint_cascade(files)
        self.assertFalse(report.valid)
        codes = {f.code for f in report.findings}
        self.assertIn("CONTRADICTORY_DIRECTIVE", codes)

    def test_detects_conflicting_tool_family_across_siblings_ignored(self) -> None:
        files = {
            "AGENTS.md": "# Root\n## Build\n- Run make\n## Test\n- Keep tests fast\n",
            "apps/py/AGENTS.md": "## Test\n- Use pytest\n",
            "apps/js/AGENTS.md": "## Test\n- Use unittest\n",
        }
        report = lint_cascade(files)
        self.assertTrue(report.valid)

    def test_detects_duplicates_and_missing_sections(self) -> None:
        files = {
            "AGENTS.md": "# Root\n- Never leak secrets\n",
            "libs/core/AGENTS.md": "# Core\n- Never leak secrets\n",
        }
        report = lint_cascade(files)
        codes = {f.code for f in report.findings}
        self.assertIn("DUPLICATE_DIRECTIVE", codes)
        self.assertIn("MISSING_REQUIRED_SECTION", codes)

    def test_enforces_token_budget_limits(self) -> None:
        files = {
            "AGENTS.md": "# Root\n## Build\n- ok\n## Test\n- ok\n" + ("word " * 300),
        }
        policy = CascadePolicy(max_file_tokens=100, max_total_tokens=150)
        report = lint_cascade(files, policy=policy)
        self.assertFalse(report.valid)
        codes = {f.code for f in report.findings}
        self.assertIn("FILE_TOKEN_BUDGET_EXCEEDED", codes)
        self.assertIn("TOTAL_TOKEN_BUDGET_EXCEEDED", codes)

    def test_lint_directory_discovers_nested_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("## Build\n- make\n## Test\n- use npm\n", encoding="utf-8")
            sub = root / "packages" / "ui"
            sub.mkdir(parents=True)
            (sub / "AGENTS.md").write_text("## Test\n- use pnpm\n", encoding="utf-8")
            report = lint_directory(str(root))
            self.assertFalse(report.valid)
            self.assertIn("CONFLICTING_TOOL_CHOICE", {f.code for f in report.findings})

    def test_invalid_inputs_raise_error(self) -> None:
        with self.assertRaises(AgentsMdError):
            lint_cascade({})
        with self.assertRaises(AgentsMdError):
            lint_cascade({"README.md": "wrong file"})

    def test_cli_demo_and_input_json(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["--demo"])
        self.assertEqual(rc, 0)
        demo_out = json.loads(buf.getvalue())
        self.assertTrue(demo_out["demo"])
        self.assertFalse(demo_out["report"]["valid"])

        with tempfile.TemporaryDirectory() as tmp:
            json_path = Path(tmp) / "cascade.json"
            json_path.write_text(
                json.dumps({"AGENTS.md": "## Build\n- build\n## Test\n- Always run pytest\n"}),
                encoding="utf-8",
            )
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = cli_main(["--input", str(json_path)])
            self.assertEqual(rc2, 0)
            self.assertTrue(json.loads(buf2.getvalue())["valid"])


if __name__ == "__main__":
    unittest.main()
