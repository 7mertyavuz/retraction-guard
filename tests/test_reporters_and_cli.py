"""Tests for terminal, JSON, GitHub, SARIF 2.1.0, Markdown reporters and CLI commands."""

import json
from pathlib import Path

from retraction_guard.cli import main as cli_main
from retraction_guard.models import CheckReport, Finding
from retraction_guard.reporters import render_report

EXAMPLES_ROOT = Path(__file__).resolve().parents[1] / "examples"
DEMO_DIR = EXAMPLES_ROOT / "ml-benchmark-paper"
DEMO_REGISTRY = DEMO_DIR / "retractions.json"
BROKEN_DIR = EXAMPLES_ROOT / "broken_demo"


def _sample_report() -> CheckReport:
    finding = Finding(
        rule_type="retraction-residue",
        rule_id="unmatched-batch-speedup",
        file="docs/summary.md",
        line=12,
        matched_text="2.03x speedup",
        message="Matched unlabeled retraction pattern.",
        replacement="Use 1.06x.",
        snippet="| Fast | 2.03x speedup |",
    )
    return CheckReport(
        findings=(finding,),
        scanned_files=("docs/summary.md", "README.md"),
        canonical_counts={"retractions": 1, "narrowings": 0, "combined": 1},
        coverage={"scanned_entries": 1, "total_entries": 1, "unscanned_ids": [], "coverage_pct": 100.0},
        duration_ms=4.2,
    )


def test_all_five_reporters():
    report = _sample_report()

    term = render_report(report, fmt="terminal")
    assert "FAIL [retraction-residue] docs/summary.md:12" in term

    parsed_json = json.loads(render_report(report, fmt="json"))
    assert parsed_json["ok"] is False
    assert parsed_json["violation_count"] == 1

    gh = render_report(report, fmt="github")
    assert "::error file=docs/summary.md,line=12,title=[retraction-residue] unmatched-batch-speedup::" in gh

    sarif = json.loads(render_report(report, fmt="sarif"))
    assert sarif["version"] == "2.1.0"
    assert sarif["runs"][0]["tool"]["driver"]["name"] == "retraction-guard"
    assert sarif["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["region"]["startLine"] == 12

    md = render_report(report, fmt="markdown")
    assert "| `retraction-residue` | `unmatched-batch-speedup` | `docs/summary.md:12` |" in md


def test_cli_init_validate_stats_self_test_and_check(tmp_path, capsys):
    reg_out = tmp_path / "retractions.json"
    assert cli_main(["init", "--output", str(reg_out)]) == 0
    assert reg_out.is_file()
    # Refuses overwrite without --force.
    assert cli_main(["init", "--output", str(reg_out)]) == 2

    assert cli_main(["validate", "--registry", str(reg_out)]) == 0
    assert cli_main(["validate", "--registry", str(DEMO_REGISTRY)]) == 0
    capsys.readouterr()

    assert cli_main(["stats", "--registry", str(DEMO_REGISTRY), "--root", str(DEMO_DIR), "--format", "json"]) == 0
    stats_payload = json.loads(capsys.readouterr().out)
    assert stats_payload["canonical_counts"] == {"retractions": 3, "narrowings": 2, "combined": 5, "cases": 6}

    assert cli_main(["self-test", "--registry", str(DEMO_REGISTRY), "--root", str(DEMO_DIR)]) == 0
    capsys.readouterr()

    sarif_file = tmp_path / "out.sarif"
    assert cli_main([
        "check",
        "--registry", str(DEMO_REGISTRY),
        "--root", str(DEMO_DIR),
        "--format", "sarif",
        "--output", str(sarif_file),
    ]) == 0
    sarif_data = json.loads(sarif_file.read_text(encoding="utf-8"))
    assert sarif_data["runs"][0]["results"] == []

    # Broken demo returns exit code 1 cleanly.
    assert cli_main([
        "check",
        "--registry", str(DEMO_REGISTRY),
        "--root", str(BROKEN_DIR),
        "--no-color",
    ]) == 1

    # Missing registry exits with code 2.
    import pytest

    with pytest.raises(SystemExit) as exc:
        cli_main(["validate", "--registry", str(tmp_path / "missing.json")])
    assert exc.value.code == 2
