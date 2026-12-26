"""Core parser, contradiction detector, and token budget linter for AGENTS.md cascades."""
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any, Dict, List, Optional, Set, Tuple


POSITIVE_MARKERS = (
    "always",
    "must",
    "require",
    "requires",
    "required",
    "prefer",
    "use",
    "enable",
    "run",
    "enforce",
)

NEGATIVE_MARKERS = (
    "never",
    "do not",
    "don't",
    "dont",
    "avoid",
    "forbid",
    "forbidden",
    "prohibit",
    "prohibited",
    "ban",
    "banned",
    "disable",
    "skip",
    "no ",
)

TOOL_FAMILIES: Dict[str, Tuple[str, ...]] = {
    "python_test_runner": ("pytest", "unittest", "nose", "ward"),
    "js_package_manager": ("npm", "pnpm", "yarn", "bun"),
    "python_package_manager": ("pip", "uv", "poetry", "pipenv", "conda"),
    "indentation": ("tabs", "spaces"),
    "js_runtime": ("node", "deno", "bun"),
    "linter": ("ruff", "flake8", "pylint", "eslint", "biome"),
}

STOP_WORDS: Set[str] = {
    "the", "a", "an", "to", "for", "in", "on", "of", "and", "or", "with",
    "all", "any", "only", "when", "before", "after", "unit", "tests", "test",
    "code", "files", "repo", "please", "ensure", "that", "this", "it",
}

HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*$")
BULLET_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.+?)\s*$")
TOKEN_SPLIT_RE = re.compile(r"[a-z0-9_.-]+")


class AgentsMdError(ValueError):
    """Raised when input AGENTS.md mapping or directory is invalid."""


@dataclass(frozen=True)
class CascadePolicy:
    """Configuration policy for linting an AGENTS.md cascade."""

    max_file_tokens: int = 1200
    max_total_tokens: int = 3500
    max_cascade_depth: int = 5
    required_root_sections: Tuple[str, ...] = ("build", "test")
    chars_per_token: float = 4.0
    flag_duplicates: bool = True


@dataclass(frozen=True)
class DirectiveRule:
    """Single extracted directive from an AGENTS.md file."""

    path: str
    line_no: int
    section: str
    raw_text: str
    polarity: str
    subject_tokens: Tuple[str, ...]
    family_choices: Tuple[Tuple[str, str], ...]
    fingerprint: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "line_no": self.line_no,
            "section": self.section,
            "raw_text": self.raw_text,
            "polarity": self.polarity,
            "subject_tokens": list(self.subject_tokens),
            "family_choices": [list(item) for item in self.family_choices],
        }


@dataclass(frozen=True)
class CascadeFinding:
    """Actionable diagnostic emitted by the cascade linter."""

    code: str
    severity: str
    path: str
    line_no: int
    message: str
    related_path: str = ""
    related_line: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "path": self.path,
            "line_no": self.line_no,
            "message": self.message,
            "related_path": self.related_path,
            "related_line": self.related_line,
        }


@dataclass
class CascadeLintReport:
    """Full lint summary for an AGENTS.md monorepo hierarchy."""

    files_scanned: List[str]
    total_tokens: int
    per_file_tokens: Dict[str, int]
    max_depth_seen: int
    directives: List[DirectiveRule] = field(default_factory=list)
    findings: List[CascadeFinding] = field(default_factory=list)
    missing_sections: List[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not any(f.severity == "error" for f in self.findings)

    @property
    def score(self) -> int:
        penalty = 0
        for finding in self.findings:
            penalty += 25 if finding.severity == "error" else 8
        return max(0, 100 - penalty)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "score": self.score,
            "files_scanned": self.files_scanned,
            "total_tokens": self.total_tokens,
            "per_file_tokens": self.per_file_tokens,
            "max_depth_seen": self.max_depth_seen,
            "missing_sections": self.missing_sections,
            "directive_count": len(self.directives),
            "findings": [f.to_dict() for f in self.findings],
        }


def _normalize_rel_path(raw_path: str) -> str:
    cleaned = raw_path.replace("\\", "/").strip().lstrip("./")
    if not cleaned:
        raise AgentsMdError("AGENTS.md path cannot be empty.")
    posix = PurePosixPath(cleaned)
    if posix.name != "AGENTS.md":
        raise AgentsMdError(f"Expected filename 'AGENTS.md', got '{raw_path}'.")
    if ".." in posix.parts or posix.is_absolute():
        raise AgentsMdError(f"Unsafe relative path '{raw_path}'.")
    return str(posix)


def _estimate_tokens(text: str, chars_per_token: float) -> int:
    if not text.strip():
        return 0
    return int(math.ceil(len(text) / max(1.0, chars_per_token)))


def _detect_polarity(lowered: str) -> str:
    has_neg = any(marker in lowered for marker in NEGATIVE_MARKERS)
    has_pos = any(re.search(rf"\b{re.escape(m)}\b", lowered) for m in POSITIVE_MARKERS)
    if has_neg:
        return "negative"
    if has_pos:
        return "positive"
    return "neutral"


def _extract_subject_tokens(lowered: str) -> Tuple[str, ...]:
    tokens = TOKEN_SPLIT_RE.findall(lowered)
    marker_words = set(POSITIVE_MARKERS) | {"never", "avoid", "forbid", "forbidden", "ban", "banned", "disable", "skip", "dont", "don", "not", "do", "no"}
    filtered = [t for t in tokens if t not in STOP_WORDS and t not in marker_words and len(t) > 1]
    seen: List[str] = []
    for tok in filtered:
        if tok not in seen:
            seen.append(tok)
    return tuple(seen[:8])


def _extract_family_choices(lowered: str, polarity: str) -> Tuple[Tuple[str, str], ...]:
    if polarity == "negative":
        return ()
    tokens = set(TOKEN_SPLIT_RE.findall(lowered))
    choices: List[Tuple[str, str]] = []
    for family, members in TOOL_FAMILIES.items():
        for member in members:
            if member in tokens:
                choices.append((family, member))
    return tuple(choices)


def _parse_file(rel_path: str, content: str) -> Tuple[List[str], List[DirectiveRule]]:
    headings: List[str] = []
    rules: List[DirectiveRule] = []
    current_section = "general"

    for idx, line in enumerate(content.splitlines(), start=1):
        h_match = HEADING_RE.match(line)
        if h_match:
            heading_text = h_match.group(2).strip().lower()
            headings.append(heading_text)
            current_section = heading_text
            continue

        b_match = BULLET_RE.match(line)
        if b_match:
            raw_rule = b_match.group(1).strip()
            lowered = raw_rule.lower()
            polarity = _detect_polarity(lowered)
            subj = _extract_subject_tokens(lowered)
            families = _extract_family_choices(lowered, polarity)
            fingerprint = " ".join(TOKEN_SPLIT_RE.findall(lowered))
            rules.append(
                DirectiveRule(
                    path=rel_path,
                    line_no=idx,
                    section=current_section,
                    raw_text=raw_rule,
                    polarity=polarity,
                    subject_tokens=subj,
                    family_choices=families,
                    fingerprint=fingerprint,
                )
            )
    return headings, rules


def _is_ancestor_or_same(parent_file: str, child_file: str) -> bool:
    p_dir = PurePosixPath(parent_file).parent
    c_dir = PurePosixPath(child_file).parent
    if str(p_dir) == ".":
        return True
    try:
        c_dir.relative_to(p_dir)
        return True
    except ValueError:
        return False


def _compare_rules(a: DirectiveRule, b: DirectiveRule) -> Optional[Tuple[str, str]]:
    if not (_is_ancestor_or_same(a.path, b.path) or _is_ancestor_or_same(b.path, a.path)):
        return None

    # 1. Explicit positive vs negative contradiction on shared subject tokens
    if {a.polarity, b.polarity} == {"positive", "negative"}:
        shared = set(a.subject_tokens) & set(b.subject_tokens)
        if shared:
            return (
                "CONTRADICTORY_DIRECTIVE",
                f"Contradictory directives on {sorted(shared)}: '{a.raw_text}' vs '{b.raw_text}'.",
            )

    # 2. Mutually exclusive tool choice within same family
    a_fam = dict(a.family_choices)
    b_fam = dict(b.family_choices)
    for fam in set(a_fam) & set(b_fam):
        if a_fam[fam] != b_fam[fam]:
            return (
                "CONFLICTING_TOOL_CHOICE",
                f"Conflicting {fam} directives: '{a_fam[fam]}' vs '{b_fam[fam]}'.",
            )
    return None


def lint_cascade(
    files: Dict[str, str],
    policy: Optional[CascadePolicy] = None,
) -> CascadeLintReport:
    """Lint an in-memory mapping of relative AGENTS.md paths to markdown contents."""
    if not isinstance(files, dict) or not files:
        raise AgentsMdError("Provide a non-empty mapping of AGENTS.md paths to contents.")

    pol = policy or CascadePolicy()
    normalized_files: Dict[str, str] = {}
    for raw_path, content in files.items():
        if not isinstance(content, str):
            raise AgentsMdError(f"Content for '{raw_path}' must be a string.")
        norm = _normalize_rel_path(raw_path)
        normalized_files[norm] = content

    ordered_paths = sorted(normalized_files.keys(), key=lambda p: (len(PurePosixPath(p).parts), p))
    findings: List[CascadeFinding] = []
    all_rules: List[DirectiveRule] = []
    per_file_tokens: Dict[str, int] = {}
    headings_by_file: Dict[str, List[str]] = {}
    max_depth = 0

    for rel_path in ordered_paths:
        content = normalized_files[rel_path]
        depth = len(PurePosixPath(rel_path).parent.parts)
        if str(PurePosixPath(rel_path).parent) == ".":
            depth = 0
        max_depth = max(max_depth, depth)

        if depth > pol.max_cascade_depth:
            findings.append(
                CascadeFinding(
                    code="EXCESSIVE_CASCADE_DEPTH",
                    severity="warning",
                    path=rel_path,
                    line_no=1,
                    message=f"Cascade depth {depth} exceeds max_cascade_depth={pol.max_cascade_depth}.",
                )
            )

        toks = _estimate_tokens(content, pol.chars_per_token)
        per_file_tokens[rel_path] = toks
        if toks > pol.max_file_tokens:
            findings.append(
                CascadeFinding(
                    code="FILE_TOKEN_BUDGET_EXCEEDED",
                    severity="error",
                    path=rel_path,
                    line_no=1,
                    message=f"Estimated {toks} tokens exceeds max_file_tokens={pol.max_file_tokens}.",
                )
            )

        headings, rules = _parse_file(rel_path, content)
        headings_by_file[rel_path] = headings
        all_rules.extend(rules)

    total_tokens = sum(per_file_tokens.values())
    if total_tokens > pol.max_total_tokens:
        findings.append(
            CascadeFinding(
                code="TOTAL_TOKEN_BUDGET_EXCEEDED",
                severity="error",
                path=ordered_paths[0],
                line_no=1,
                message=f"Cascade total {total_tokens} tokens exceeds max_total_tokens={pol.max_total_tokens}.",
            )
        )

    # Check required sections across combined root or project coverage
    all_headings_joined = " | ".join(h for hs in headings_by_file.values() for h in hs)
    missing_sections: List[str] = []
    for req in pol.required_root_sections:
        if req.lower() not in all_headings_joined:
            missing_sections.append(req)
            findings.append(
                CascadeFinding(
                    code="MISSING_REQUIRED_SECTION",
                    severity="warning",
                    path=ordered_paths[0],
                    line_no=1,
                    message=f"Missing '{req}' section across AGENTS.md cascade.",
                )
            )

    # Pairwise contradiction and duplicate detection along inheritance paths
    seen_fingerprints: Dict[str, DirectiveRule] = {}
    for idx, rule_a in enumerate(all_rules):
        if pol.flag_duplicates and rule_a.fingerprint:
            prev = seen_fingerprints.get(rule_a.fingerprint)
            if prev is not None and (_is_ancestor_or_same(prev.path, rule_a.path) or prev.path == rule_a.path):
                findings.append(
                    CascadeFinding(
                        code="DUPLICATE_DIRECTIVE",
                        severity="warning",
                        path=rule_a.path,
                        line_no=rule_a.line_no,
                        message=f"Directive duplicates '{prev.path}:{prev.line_no}'.",
                        related_path=prev.path,
                        related_line=prev.line_no,
                    )
                )
            else:
                seen_fingerprints[rule_a.fingerprint] = rule_a

        for rule_b in all_rules[idx + 1:]:
            conflict = _compare_rules(rule_a, rule_b)
            if conflict is not None:
                code, msg = conflict
                findings.append(
                    CascadeFinding(
                        code=code,
                        severity="error",
                        path=rule_b.path,
                        line_no=rule_b.line_no,
                        message=msg,
                        related_path=rule_a.path,
                        related_line=rule_a.line_no,
                    )
                )

    return CascadeLintReport(
        files_scanned=ordered_paths,
        total_tokens=total_tokens,
        per_file_tokens=per_file_tokens,
        max_depth_seen=max_depth,
        directives=all_rules,
        findings=findings,
        missing_sections=missing_sections,
    )


def lint_directory(
    root_dir: str,
    policy: Optional[CascadePolicy] = None,
) -> CascadeLintReport:
    """Discover all AGENTS.md files under root_dir and run cascade linting."""
    if not os.path.isdir(root_dir):
        raise AgentsMdError(f"Directory does not exist: '{root_dir}'.")

    discovered: Dict[str, str] = {}
    for current, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in ("node_modules", "__pycache__", ".venv")]
        if "AGENTS.md" in filenames:
            full = os.path.join(current, "AGENTS.md")
            rel = os.path.relpath(full, root_dir).replace("\\", "/")
            with open(full, "r", encoding="utf-8") as fh:
                discovered[rel] = fh.read()

    if not discovered:
        raise AgentsMdError(f"No AGENTS.md files found under '{root_dir}'.")
    return lint_cascade(discovered, policy=policy)
