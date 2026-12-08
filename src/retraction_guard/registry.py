"""Registry loading, schema validation, vacuous-rule detection, and canonical counts."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from .models import (
    DEFAULT_ALLOWED_CONTEXT,
    VALID_CATEGORIES,
    ClaimEntry,
    CountConfig,
    CountException,
    Registry,
)
from .normalize import fold_text, normalize_pattern


def _parse_entry(raw: dict[str, Any]) -> ClaimEntry:
    return ClaimEntry(
        id=str(raw.get("id", "")).strip(),
        category=str(raw.get("category", "")).strip(),
        claim=str(raw.get("claim", "")).strip(),
        replacement=str(raw.get("replacement", "")).strip(),
        forbidden_patterns=tuple(str(p) for p in raw.get("forbidden_patterns", ())),
        forbidden_regex=tuple(str(r) for r in raw.get("forbidden_regex", ())),
        allowed_context=tuple(str(c) for c in raw.get("allowed_context", ())),
        context_lines=int(raw.get("context_lines", 3)),
        scan=bool(raw.get("scan", True)),
        scan_disabled_reason=str(raw.get("scan_disabled_reason", "")).strip(),
        same_claim=(str(raw["same_claim"]).strip() if raw.get("same_claim") else None),
        date=str(raw.get("date", "")).strip(),
        commit=str(raw.get("commit", "")).strip(),
        source=str(raw.get("source", "")).strip(),
    )


def _parse_count_config(raw: dict[str, Any] | None) -> CountConfig:
    if not raw:
        return CountConfig()
    exceptions = tuple(
        CountException(
            file=str(exc.get("file", "")).strip().replace("\\", "/"),
            phrase=str(exc.get("phrase", "")).strip(),
            reason=str(exc.get("reason", "")).strip(),
        )
        for exc in raw.get("exceptions", ())
    )
    return CountConfig(
        enabled=bool(raw.get("enabled", True)),
        catalog_file=(str(raw["catalog_file"]).strip() if raw.get("catalog_file") else None),
        catalog_heading_regex=str(raw.get("catalog_heading_regex", r"^## (\d+)\s*[·.:-]")),
        max_exceptions=int(raw.get("max_exceptions", 10)),
        exceptions=exceptions,
    )


def load_registry(path: Path | str) -> Registry:
    """Load and parse a JSON retraction registry from disk."""
    p = Path(path)
    with p.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Registry root must be a JSON object: {p}")

    raw_entries = data.get("entries")
    if not isinstance(raw_entries, list):
        raise ValueError(f"Registry 'entries' must be a JSON list: {p}")

    entries = tuple(_parse_entry(item) for item in raw_entries)
    raw_global = data.get("global_allowed_context")
    global_ctx = tuple(
        str(c) for c in (raw_global if raw_global is not None else DEFAULT_ALLOWED_CONTEXT)
    )
    exempt = tuple(str(f).replace("\\", "/") for f in data.get("exempt_files", ()))
    count_cfg = _parse_count_config(data.get("count_config"))
    known_keys = {
        "$schema",
        "schema_version",
        "global_allowed_context",
        "exempt_files",
        "count_config",
        "entries",
    }
    metadata = {k: v for k, v in data.items() if k not in known_keys}
    return Registry(
        entries=entries,
        global_allowed_context=global_ctx,
        exempt_files=exempt,
        count_config=count_cfg,
        schema_version=str(data.get("schema_version", "1.0")),
        metadata=metadata,
    )


def validate_registry(registry: Registry) -> list[str]:
    """Validate structural integrity, blind-spot rules, regexes, and vacuous-rule safety."""
    errors: list[str] = []
    seen_ids: set[str] = set()
    primary_ids: set[str] = set()

    for idx, entry in enumerate(registry.entries):
        label = entry.id or f"entries[{idx}]"
        if not entry.id:
            errors.append(f"entries[{idx}]: missing non-empty 'id'.")
        elif entry.id in seen_ids:
            errors.append(f"Duplicate entry id: '{entry.id}'.")
        else:
            seen_ids.add(entry.id)
            if entry.same_claim is None:
                primary_ids.add(entry.id)

        if not entry.claim:
            errors.append(f"{label}: missing non-empty 'claim'.")
        if entry.category not in VALID_CATEGORIES:
            errors.append(
                f"{label}: invalid category '{entry.category}' (expected one of {VALID_CATEGORIES})."
            )
        if entry.context_lines < 0:
            errors.append(f"{label}: 'context_lines' must be >= 0.")

        if not entry.scan and not entry.scan_disabled_reason:
            errors.append(
                f"{label}: 'scan' is false without 'scan_disabled_reason' (silent blind spot)."
            )
        if entry.scan and not entry.forbidden_patterns and not entry.forbidden_regex:
            errors.append(
                f"{label}: scanned entry must define 'forbidden_patterns' or 'forbidden_regex'."
            )

        for rx in entry.forbidden_regex:
            try:
                re.compile(rx, re.IGNORECASE)
            except re.error as exc:
                errors.append(f"{label}: invalid regex {rx!r}: {exc}")

        if entry.scan:
            all_ctx = [fold_text(c) for c in (registry.global_allowed_context + entry.allowed_context)]
            markers = [c for c in all_ctx if c.strip("~*`\\ \t\n")]
            for pat in entry.forbidden_patterns:
                npat = normalize_pattern(pat)
                if not npat:
                    errors.append(f"{label}: empty normalized forbidden_pattern {pat!r}.")
                    continue
                for marker in markers:
                    if marker in npat:
                        errors.append(
                            f"{label}: vacuous rule — allowed context {marker!r} is a substring of forbidden pattern {pat!r}."
                        )

    for entry in registry.entries:
        if entry.same_claim is not None:
            if entry.same_claim == entry.id:
                errors.append(f"{entry.id}: 'same_claim' cannot reference itself.")
            elif entry.same_claim not in primary_ids:
                errors.append(
                    f"{entry.id}: 'same_claim' target '{entry.same_claim}' must be an existing primary entry."
                )

    cfg = registry.count_config
    try:
        re.compile(cfg.catalog_heading_regex, re.MULTILINE)
    except re.error as exc:
        errors.append(f"count_config.catalog_heading_regex: invalid regex: {exc}")

    if len(cfg.exceptions) > cfg.max_exceptions:
        errors.append(
            f"count_config.exceptions ({len(cfg.exceptions)}) exceeds max_exceptions ({cfg.max_exceptions})."
        )
    for idx, exc_item in enumerate(cfg.exceptions):
        if not exc_item.file or not exc_item.phrase or not exc_item.reason:
            errors.append(
                f"count_config.exceptions[{idx}]: 'file', 'phrase', and 'reason' must all be non-empty."
            )

    return errors


def parse_catalog_cases(catalog_path: Path, heading_regex: str) -> int:
    """Count numbered methodology cases in a catalog file and assert 1..N sequence."""
    text = catalog_path.read_text(encoding="utf-8")
    matches = re.findall(heading_regex, text, re.MULTILINE)
    if not matches:
        return 0
    ids = [int(m if isinstance(m, str) else m[0]) for m in matches]
    expected = list(range(1, len(ids) + 1))
    if ids != expected:
        raise ValueError(
            f"Catalog headings in {catalog_path} are not sequential 1..{len(ids)}: {ids}"
        )
    return len(ids)


def compute_canonical_counts(registry: Registry, root: Path | None = None) -> dict[str, int]:
    """Derive canonical retraction, narrowing, combined, and optional catalog case totals."""
    primary = [e for e in registry.entries if e.same_claim is None]
    retractions = sum(1 for e in primary if e.category == "retraction")
    narrowings = sum(1 for e in primary if e.category == "narrowing")
    counts: dict[str, int] = {
        "retractions": retractions,
        "narrowings": narrowings,
        "combined": retractions + narrowings,
    }
    if root is not None and registry.count_config.catalog_file:
        catalog_path = Path(root) / registry.count_config.catalog_file
        if catalog_path.is_file():
            counts["cases"] = parse_catalog_cases(
                catalog_path, registry.count_config.catalog_heading_regex
            )
    return counts


def coverage_stats(registry: Registry) -> dict[str, Any]:
    """Compute automated residue-scan coverage and surface explicit unscanned blind spots."""
    total = len(registry.entries)
    primary = sum(1 for e in registry.entries if e.same_claim is None)
    scanned = sum(1 for e in registry.entries if e.scan)
    unscanned_ids = [e.id for e in registry.entries if not e.scan]
    pct = (100.0 * scanned / total) if total else 100.0
    return {
        "total_entries": total,
        "primary_entries": primary,
        "scanned_entries": scanned,
        "unscanned_entries": len(unscanned_ids),
        "unscanned_ids": unscanned_ids,
        "coverage_pct": round(pct, 2),
    }


def scaffold_registry_dict() -> dict[str, Any]:
    """Return a clean, valid starter registry dictionary for `retraction-guard init`."""
    return {
        "$schema": "https://raw.githubusercontent.com/7mertyavuz/retraction-guard/main/schemas/retractions.schema.json",
        "schema_version": "1.0",
        "global_allowed_context": list(DEFAULT_ALLOWED_CONTEXT),
        "exempt_files": [
            "retractions.json",
            "docs/retractions.json",
            "tests/*",
        ],
        "count_config": {
            "enabled": True,
            "max_exceptions": 10,
            "exceptions": [],
        },
        "entries": [
            {
                "id": "example-baseline-speedup",
                "category": "retraction",
                "claim": "Early draft claimed a 2.0x throughput gain before normalizing batch size.",
                "replacement": "Matched-batch throughput is 1.04x; update all prose and tables accordingly.",
                "forbidden_patterns": [
                    "2.0x throughput gain",
                    "twice as fast without batch matching",
                ],
                "forbidden_regex": [],
                "context_lines": 3,
                "scan": True,
                "date": "2026-01-15",
            }
        ],
    }
