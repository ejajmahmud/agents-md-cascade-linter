"""AGENTS.md Cascade Linter for nested monorepo agent instruction trees."""
from .core import (
    AgentsMdError,
    CascadeFinding,
    CascadeLintReport,
    CascadePolicy,
    DirectiveRule,
    lint_cascade,
    lint_directory,
)

__version__ = "0.1.0"
__all__ = [
    "AgentsMdError",
    "CascadeFinding",
    "CascadeLintReport",
    "CascadePolicy",
    "DirectiveRule",
    "lint_cascade",
    "lint_directory",
]
