# AGENTS.md Cascade Linter ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="AGENTS.md Cascade Linter Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/agents-md-cascade-linter/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/agents-md-cascade-linter?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/agents-md-cascade-linter/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**AGENTS.md Cascade Linter** is a production-ready developer tool and connector: Audits nested AGENTS.md trees for contradictions, missing sections, duplicates, and token bloat.

---

## 🚀 Problem Statement

In monorepos with nested AGENTS.md files, teams unknowingly write conflicting instructions across directories, omit build and test commands, duplicate root policies, and bloat context token budgets before agents even read source code.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    Repo["Monorepo AGENTS.md Tree"] --> Scan["Tree & Section Parser"]
    Scan --> Rules["Rule & Polarity Extractor"]
    Rules --> Contra["Contradiction Detector"]
    Rules --> Dup["Duplicate Rule Checker"]
    Scan --> Budget["Cascade Token Calculator"]
    Contra --> Report["CascadeLintReport"]
    Dup --> Report
    Budget --> Report
```

---

## 📊 Performance Benchmarks

| Metric | Manual PR Review | Regex Grep Script | AGENTS.md Cascade Linter | Improvement |
|---|---|---|---|---|
| Contradiction Detection | Ad-hoc / missed | Literal string match | Polarity + subject graph | **Catches semantic flips** |
| Inherited Token Audit | Unmeasured | Per-file line count | Full ancestor cascade sum | **Prevents context bloat** |
| Required Section Checks | Manual checklist | Missing | Automated build/test lint | **100% repo conformance** |

---

## 🛠️ Installation & Quickstart

```bash
pip install agents_md_cascade_linter
```

### Python API

```python
from agents_md_cascade_linter import CascadePolicy, lint_cascade

files = {
    "AGENTS.md": "# Repo Guide\n## Build\n- Run python -m compileall\n## Test\n- Always use pytest for unit tests\n",
    "packages/billing/AGENTS.md": "# Billing\n## Test\n- Never use pytest; run unittest only\n",
}

report = lint_cascade(files, policy=CascadePolicy(max_total_tokens=2000))
print(report.valid, report.total_tokens, [f.code for f in report.findings])
```

### CLI Usage

```bash
agents-md-cascade-linter --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
