"""Tests for canonical count consistency, exceptions, sabotage self-tests, and pytest helpers."""

from pathlib import Path
import shutil

import pytest

from retraction_guard.counts import parse_catalog_cases, scan_text_for_counts
from retraction_guard.models import CountConfig, CountException
from retraction_guard.registry import load_registry, validate_registry
from retraction_guard.sabotage import run_sabotage_suite
from retraction_guard.testing import assert_repo_clean, assert_sabotage_effective

EXAMPLES_ROOT = Path(__file__).resolve().parents[1] / "examples"
DEMO_DIR = EXAMPLES_ROOT / "ml-benchmark-paper"
DEMO_REGISTRY = DEMO_DIR / "retractions.json"


def test_counts_catch_english_and_turkish_drift_and_skip_code_strike():
    canonical = {"retractions": 3, "narrowings": 2, "combined": 5, "cases": 6}
    cfg = CountConfig(
        enabled=True,
        exceptions=(
            CountException(file="CHANGELOG.md", phrase="four cases", reason="Historical milestone"),
        ),
    )

    prose = (
        "This paper reports seven retractions across benchmarks.\n"
        "Also yedi geri cekme ve 9 narrowings noted.\n"
        "Old strikethrough: ~~nine retractions~~ updated to three retractions.\n"
        "```text\n99 retractions in fixture\n```\n"
        "Section §2 cases and 2.2 Notable cases stay ignored.\n"
    )
    findings = scan_text_for_counts(prose, "README.md", canonical, cfg)
    assert len(findings) == 3
    assert [f.line for f in findings] == [1, 2, 2]

    # Exempt historical phrase in CHANGELOG.md passes cleanly.
    changelog = "v0.2 documented four cases; v0.3 tracks 6 cases."
    assert scan_text_for_counts(changelog, "CHANGELOG.md", canonical, cfg) == []


def test_parse_catalog_cases_rejects_gaps(tmp_path):
    cat = tmp_path / "CATALOG.md"
    cat.write_text("## 1 · First\n## 3 · Gap\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not sequential"):
        parse_catalog_cases(cat, r"^## (\d+)\s*[·.:-]")


def test_sabotage_suite_passes_on_demo_registry():
    reg = load_registry(DEMO_REGISTRY)
    assert validate_registry(reg) == []
    sab = run_sabotage_suite(reg, root=DEMO_DIR)
    assert sab.ok
    assert len(sab.cases) >= 15


def test_pytest_assertion_helpers_clean_and_sabotaged(tmp_path):
    report = assert_repo_clean(DEMO_REGISTRY, root=DEMO_DIR)
    assert report.ok
    assert_sabotage_effective(DEMO_REGISTRY, root=DEMO_DIR)

    # Copy demo and inject a residue violation to verify assert_repo_clean fails loudly.
    broken = tmp_path / "repo"
    shutil.copytree(DEMO_DIR, broken)
    (broken / "NOTES.md").write_text(
        "Unlabeled claim: 2.03x faster without budget matching.\n",
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="unmatched-batch-speedup"):
        assert_repo_clean(broken / "retractions.json", root=broken)
