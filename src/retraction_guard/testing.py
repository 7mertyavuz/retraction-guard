"""Drop-in pytest assertion helpers for consuming repositories."""

from __future__ import annotations

from pathlib import Path

from .counts import scan_files_for_counts
from .models import CheckReport
from .registry import (
    compute_canonical_counts,
    coverage_stats,
    load_registry,
    validate_registry,
)
from .reporters import format_terminal
from .residue import discover_markdown_files, scan_files_for_residue
from .sabotage import run_sabotage_suite


def assert_repo_clean(
    registry_path: Path | str,
    root: Path | str | None = None,
    check_counts: bool = True,
) -> CheckReport:
    """Assert that a repository has no unlabeled retraction residue or count drift."""
    reg_path = Path(registry_path).resolve()
    root_path = Path(root).resolve() if root is not None else reg_path.parent
    registry = load_registry(reg_path)
    errors = validate_registry(registry)
    if errors:
        raise AssertionError("Invalid retraction registry:\n" + "\n".join(f"- {e}" for e in errors))

    files = discover_markdown_files(root_path, registry.exempt_files)
    findings = list(scan_files_for_residue(root_path, files, registry))
    canonical = compute_canonical_counts(registry, root=root_path)
    if check_counts and registry.count_config.enabled:
        findings.extend(scan_files_for_counts(root_path, files, canonical, registry.count_config))

    findings.sort(key=lambda f: (f.file, f.line, f.rule_id))
    report = CheckReport(
        findings=tuple(findings),
        scanned_files=tuple(p.as_posix() for p in files),
        canonical_counts=canonical,
        coverage=coverage_stats(registry),
    )
    if not report.ok:
        raise AssertionError(format_terminal(report, color=False))
    return report


def assert_sabotage_effective(
    registry_path: Path | str,
    root: Path | str | None = None,
) -> None:
    """Assert that every active rule catches injected violations and passes labeled text."""
    reg_path = Path(registry_path).resolve()
    root_path = Path(root).resolve() if root is not None else reg_path.parent
    registry = load_registry(reg_path)
    sab_report = run_sabotage_suite(registry, root=root_path)
    failed = [c for c in sab_report.cases if not c.passed]
    if failed:
        lines = [f"- {c.name}: {c.detail}" for c in failed]
        raise AssertionError("Sabotage self-test failed:\n" + "\n".join(lines))
