# `retraction-guard`

**Stop retracted claims and stale numbers from surviving silently across your Markdown docs.**

[![CI](https://github.com/7mertyavuz/retraction-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/7mertyavuz/retraction-guard/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](pyproject.toml)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero%20(stdlib%20only)-2ea44f.svg)](pyproject.toml)

> **Türkçe Özet:** Araştırma ve mühendislik depolarında düzeltilen veya geri çekilen bir iddia ana dokümanda güncellense bile README, özet veya tablolarda etiketsiz kalabiliyor; farklı dosyalarda çelişen "geri çekme/vaka sayıları" oluşabiliyor. `retraction-guard`, dış bağımlılığı olmayan (saf Python `3.10+` stdlib) bir CLI + GitHub Action + `pytest` kapısıdır: Markdown biçimlendirmesini ve satır kırılımlarını normalize eder, tablo satırı izolasyonuyla komşu satır maskelemesini önler, kanonik sayım tutarlılığını zorlar ve çift yönlü sabotaj testiyle kendi kurallarının gerçekten çalıştığını kanıtlar.

---

## Why `retraction-guard`?

In real research and AI-assisted coding workflows, the same documentation failure happens repeatedly:

1. A benchmark or claim is falsified and corrected in `BENCHMARKS.md`, **but stale copies survive unlabeled** in `README.md`, slide summaries, or release notes.
2. AI coding assistants and multi-author edits re-introduce previously retracted phrases or **drift on canonical totals** (e.g. prose claiming `"7 retractions"` when the registry has `3 retractions` and `2 narrowings`).
3. Naive linters break on line wraps, `**bold**` formatting, or Markdown tables where a `[RETRACTED]` tag on row `i` accidentally masks an unlabeled violation on row `i+1`.

`retraction-guard` enforces **preserve-don't-erase honesty**: old claims may remain visible in changelogs and tables for audit transparency (`~~strikethrough~~` + `[RETRACTED]`), **never unlabeled**.

---

## Architecture & Pipeline

```mermaid
flowchart LR
    A["retractions.json + Schema Validator"] --> B["Markdown Discovery (git ls-files / walk)"]
    B --> C["Offset-Mapped Normalizer (bold/strike/newline fold)"]
    C --> D["Residue Scanner (Table-Row Isolation)"]
    C --> E["Count Consistency Checker (Digits + EN/TR Words)"]
    D --> F["Reporters: Terminal | JSON | GitHub | SARIF 2.1.0 | Markdown"]
    E --> F
    A --> G["Bidirectional Sabotage Self-Test"]
```

---

## Example Failure Output

Running against the included broken demo (`retraction-guard check --registry examples/ml-benchmark-paper/retractions.json --root examples/broken_demo`):

```text
FAIL [count-consistency] draft_paper.md:3 (canonical-retractions)
  Reported 7 retractions ('seven retractions'), but canonical registry defines 3 retractions.
  Context: This draft contains seven retractions documented informally across separate sections.
  Replacement: Update count to 3 retractions (derived from registry).
FAIL [retraction-residue] draft_paper.md:5 (unmatched-batch-speedup)
  Matched unlabeled retraction pattern 'over 2x wall-clock speedup' with no allowed retraction/narrowing marker in context.
  Context: Our solver achieves **over 2x wall-clock
  Replacement: With matched batch sizes (B=64), latency speedup is 1.06x; energy reduction remains intact.
FAIL [retraction-residue] draft_paper.md:11 (local-bptt-free-claim)
  Matched unlabeled retraction pattern 'bptt-free local learning' with no allowed retraction/narrowing marker in context.
  Context: | Parallel Scan Base | Supports bptt-free local learning in real time | Active |
  Replacement: The parallel scan computes exact reverse-mode BPTT gradients; the truly local path is forward eligibility.

FAIL (3 violations) | files=1 | counts=(retractions=3, narrowings=2, combined=5) | scan_coverage=5/6 (83.33%)
Note: unscanned registry entries (explicitly exempt): untrained-seed-variance
```

---

## Quickstart

### 1. Install (Zero External Dependencies)

```bash
pip install retraction-guard
# or directly from source:
pip install -e .
```

### 2. Initialize & Run Checks

```bash
# Generate a starter retractions.json
retraction-guard init

# Validate schema, blind-spot reasons, and vacuous-rule guards
retraction-guard validate --registry examples/ml-benchmark-paper/retractions.json

# Scan all Markdown docs for unlabeled residue & canonical count drift
retraction-guard check --registry examples/ml-benchmark-paper/retractions.json --root examples/ml-benchmark-paper

# Prove every active rule catches injected leaks AND accepts labeled strikethroughs
retraction-guard self-test --registry examples/ml-benchmark-paper/retractions.json --root examples/ml-benchmark-paper

# Print canonical counts and explicit scan-coverage ledger
retraction-guard stats --registry examples/ml-benchmark-paper/retractions.json --root examples/ml-benchmark-paper

# Generate a reviewable preserve-don't-erase unified diff (dry-run by default; pass --apply to write)
retraction-guard fix --registry examples/ml-benchmark-paper/retractions.json --root examples/broken_demo
```

### 3. Zero-Install Browser Playground

Open [`docs/demo.html`](docs/demo.html) directly in any browser (or enable GitHub Pages) to paste Markdown + `retractions.json`, inspect table-row-isolated residue findings, and preview one-click preserve-don't-erase fixes with zero installation.

---

## Integrations

### GitHub Actions (Composite Action + SARIF Code Scanning)

```yaml
- uses: actions/checkout@v4
- uses: 7mertyavuz/retraction-guard@main
  with:
    registry: docs/retractions.json
    format: github
    run-self-test: "true"
```

Or emit SARIF 2.1.0 for GitHub Security / Code Scanning:

```bash
retraction-guard check --registry retractions.json --format sarif --output retraction-guard.sarif
```

### `pre-commit` Hook

```yaml
repos:
  - repo: https://github.com/7mertyavuz/retraction-guard
    rev: v0.1.0
    hooks:
      - id: retraction-guard
        args: ["check", "--registry", "docs/retractions.json"]
```

### Drop-in `pytest` Gate

```python
from retraction_guard.testing import assert_repo_clean, assert_sabotage_effective

def test_docs_honesty_gate():
    assert_repo_clean("docs/retractions.json", root=".")
    assert_sabotage_effective("docs/retractions.json", root=".")
```

---

## Output Reporters

| Format | Flag | Target |
| :--- | :--- | :--- |
| Terminal diagnostics | `--format terminal` | Local CLI & readable remediation hints |
| Machine JSON | `--format json` | Dashboards, custom bots, release scripts |
| Workflow annotations | `--format github` | Inline PR line annotations (`::error file=...,line=...`) |
| SARIF `2.1.0` | `--format sarif` | GitHub Code Scanning & security tabs |
| PR summary table | `--format markdown` | Automated PR comment summaries |

---

## Key Design Guarantees

| Guarantee | Mechanism |
| :--- | :--- |
| **Preserve, don't erase** | Retracted claims may stay in changelogs/tables if labeled (`~~strike~~`, `[RETRACTED]`, `[NARROWED]`). |
| **Table-row isolation** | Matches inside a Markdown table row inspect **only that row**, preventing neighbor tags from hiding leaks ([Design](docs/DESIGN.md)). |
| **Formatting & wrap resilience** | Strips `*`, `~`, `` ` ``, `\` and collapses line wraps before matching while tracking exact character offsets back to source lines. |
| **Vacuous-rule prevention** | Schema validator rejects any rule whose `allowed_context` marker appears inside a `forbidden_pattern`. |
| **Explicit blind-spot accounting** | Disabling scan (`scan: false`) requires a non-empty `scan_disabled_reason`; `stats` reports exact scan coverage. |
| **Canonical count derivation** | Primary entry counts (`same_claim == null`) + sequential catalog headings derive counts from one source of truth. |
| **Bidirectional sabotage proof** | `self-test` proves every active rule fails on injected leaks and passes on strikethrough/labeled equivalents. |

---

## License

Released under the [MIT License](LICENSE).
