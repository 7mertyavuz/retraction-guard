"""Typed data models for retraction-guard registries, scan findings, and reports."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

VALID_CATEGORIES = ("retraction", "narrowing")

DEFAULT_ALLOWED_CONTEXT = (
    "~~",
    "[retracted]",
    "[narrowed]",
    "[superseded]",
    "[corrected]",
    "retracted",
    "narrowed",
    "superseded",
    "was wrong",
    "correction:",
    "scope narrowed",
)


@dataclass(frozen=True)
class ClaimEntry:
    """Single retracted or narrowed claim tracked by a registry."""

    id: str
    category: str
    claim: str
    replacement: str
    forbidden_patterns: tuple[str, ...]
    forbidden_regex: tuple[str, ...] = ()
    allowed_context: tuple[str, ...] = ()
    context_lines: int = 3
    scan: bool = True
    scan_disabled_reason: str = ""
    same_claim: str | None = None
    date: str = ""
    commit: str = ""
    source: str = ""


@dataclass(frozen=True)
class CountException:
    """Audited exception for legitimate partial or historical count phrases."""

    file: str
    phrase: str
    reason: str


@dataclass(frozen=True)
class CountConfig:
    """Configuration for canonical claim-count and catalog-case consistency."""

    enabled: bool = True
    catalog_file: str | None = None
    catalog_heading_regex: str = r"^## (\d+)\s*[·.:-]"
    max_exceptions: int = 10
    exceptions: tuple[CountException, ...] = ()


@dataclass(frozen=True)
class Registry:
    """Loaded and structured retraction registry."""

    entries: tuple[ClaimEntry, ...]
    global_allowed_context: tuple[str, ...]
    exempt_files: tuple[str, ...]
    count_config: CountConfig
    schema_version: str = "1.0"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Finding:
    """Single unlabeled residue or count-consistency violation."""

    rule_type: str
    rule_id: str
    file: str
    line: int
    matched_text: str
    message: str
    replacement: str = ""
    severity: str = "error"
    snippet: str = ""


@dataclass(frozen=True)
class CheckReport:
    """Aggregated outcome of a repository documentation scan."""

    findings: tuple[Finding, ...]
    scanned_files: tuple[str, ...]
    canonical_counts: dict[str, int]
    coverage: dict[str, Any]
    duration_ms: float = 0.0

    @property
    def ok(self) -> bool:
        return len(self.findings) == 0


@dataclass(frozen=True)
class SabotageCase:
    """Result of one bidirectional self-test injection check."""

    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class SabotageReport:
    """Aggregated outcome of running the sabotage self-test suite."""

    cases: tuple[SabotageCase, ...]

    @property
    def ok(self) -> bool:
        return all(case.passed for case in self.cases)
