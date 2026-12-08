"""retraction-guard: CI gate for retracted-claim residue and count consistency."""

__version__ = "0.1.0"

from .counts import parse_catalog_cases, scan_files_for_counts, scan_text_for_counts
from .models import CheckReport, ClaimEntry, Finding, Registry, SabotageCase, SabotageReport
from .registry import (
    compute_canonical_counts,
    coverage_stats,
    load_registry,
    validate_registry,
)
from .reporters import render_report
from .residue import discover_markdown_files, scan_files_for_residue, scan_text_for_residue
from .sabotage import run_sabotage_suite

__all__ = [
    "__version__",
    "CheckReport",
    "ClaimEntry",
    "Finding",
    "Registry",
    "SabotageCase",
    "SabotageReport",
    "compute_canonical_counts",
    "coverage_stats",
    "discover_markdown_files",
    "load_registry",
    "parse_catalog_cases",
    "render_report",
    "run_sabotage_suite",
    "scan_files_for_counts",
    "scan_files_for_residue",
    "scan_text_for_counts",
    "scan_text_for_residue",
    "validate_registry",
]
