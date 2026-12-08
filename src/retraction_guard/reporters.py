"""Output formatters: terminal, JSON, GitHub annotations, SARIF 2.1.0, and Markdown."""

from __future__ import annotations

import json

from . import __version__
from .models import CheckReport


def _c(text: str, code: str, enabled: bool) -> str:
    return f"\033[{code}m{text}\033[0m" if enabled else text


def format_terminal(report: CheckReport, color: bool = False) -> str:
    """Render human-friendly terminal diagnostics with canonical counts and remediation."""
    lines: list[str] = []
    if report.findings:
        for finding in report.findings:
            hdr = _c(f"FAIL [{finding.rule_type}]", "31;1", color)
            loc = f"{finding.file}:{finding.line}"
            lines.append(f"{hdr} {loc} ({finding.rule_id})")
            lines.append(f"  {finding.message}")
            if finding.snippet:
                lines.append(f"  Context: {finding.snippet}")
            if finding.replacement:
                lines.append(f"  Replacement: {finding.replacement}")
        lines.append("")

    status = (
        _c("PASS", "32;1", color)
        if report.ok
        else _c(f"FAIL ({len(report.findings)} violations)", "31;1", color)
    )
    cnt = report.canonical_counts
    cov = report.coverage
    cnt_parts = [f"{k}={v}" for k, v in cnt.items()]
    summary = (
        f"{status} | files={len(report.scanned_files)} "
        f"| counts=({', '.join(cnt_parts)}) "
        f"| scan_coverage={cov.get('scanned_entries', 0)}/{cov.get('total_entries', 0)} "
        f"({cov.get('coverage_pct', 100.0)}%)"
    )
    lines.append(summary)
    if cov.get("unscanned_ids"):
        lines.append(
            f"Note: unscanned registry entries (explicitly exempt): {', '.join(cov['unscanned_ids'])}"
        )
    return "\n".join(lines)


def format_json(report: CheckReport) -> str:
    """Render machine-readable JSON check output."""
    payload = {
        "ok": report.ok,
        "violation_count": len(report.findings),
        "scanned_files": list(report.scanned_files),
        "canonical_counts": report.canonical_counts,
        "coverage": report.coverage,
        "duration_ms": round(report.duration_ms, 2),
        "findings": [
            {
                "rule_type": f.rule_type,
                "rule_id": f.rule_id,
                "file": f.file,
                "line": f.line,
                "matched_text": f.matched_text,
                "message": f.message,
                "replacement": f.replacement,
                "severity": f.severity,
                "snippet": f.snippet,
            }
            for f in report.findings
        ],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def format_github(report: CheckReport) -> str:
    """Render GitHub Actions workflow command annotations plus terminal summary."""
    lines: list[str] = []
    for f in report.findings:
        msg = f"{f.message}" + (f" Replacement: {f.replacement}" if f.replacement else "")
        escaped = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        lines.append(
            f"::error file={f.file},line={f.line},title=[{f.rule_type}] {f.rule_id}::{escaped}"
        )
    lines.append(format_terminal(report, color=False))
    return "\n".join(lines)


def format_sarif(report: CheckReport, version: str = __version__) -> str:
    """Render valid SARIF 2.1.0 output compatible with GitHub Code Scanning."""
    rules_by_id: dict[str, dict[str, object]] = {}
    results: list[dict[str, object]] = []

    for f in report.findings:
        if f.rule_id not in rules_by_id:
            rules_by_id[f.rule_id] = {
                "id": f.rule_id,
                "name": f.rule_id,
                "shortDescription": {"text": f"{f.rule_type}: {f.rule_id}"},
                "defaultConfiguration": {"level": "error"},
            }
        results.append(
            {
                "ruleId": f.rule_id,
                "level": "error",
                "message": {
                    "text": f.message + (f" Replacement: {f.replacement}" if f.replacement else "")
                },
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {
                                "uri": f.file,
                                "uriBaseId": "%SRCROOT%",
                            },
                            "region": {"startLine": max(1, f.line)},
                        }
                    }
                ],
            }
        )

    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "retraction-guard",
                        "version": version,
                        "informationUri": "https://github.com/7mertyavuz/retraction-guard",
                        "rules": list(rules_by_id.values()),
                    }
                },
                "results": results,
            }
        ],
    }
    return json.dumps(sarif, indent=2, ensure_ascii=False)


def format_markdown(report: CheckReport) -> str:
    """Render a clean Markdown summary table suitable for PR comments."""
    badge = "PASS" if report.ok else f"FAIL ({len(report.findings)} violations)"
    lines = [
        f"### `retraction-guard`: **{badge}**",
        "",
        f"- **Scanned Markdown files:** `{len(report.scanned_files)}`",
        "- **Canonical counts:** "
        + ", ".join(f"`{k}={v}`" for k, v in report.canonical_counts.items()),
        f"- **Scan coverage:** `{report.coverage.get('scanned_entries', 0)}/"
        f"{report.coverage.get('total_entries', 0)}` "
        f"(`{report.coverage.get('coverage_pct', 100.0)}%`)",
    ]
    if report.findings:
        lines.extend([
            "",
            "| Rule | ID | Location | Matched |",
            "| :--- | :--- | :--- | :--- |",
        ])
        for f in report.findings:
            matched_clean = f.matched_text.replace("|", "\\|")
            lines.append(f"| `{f.rule_type}` | `{f.rule_id}` | `{f.file}:{f.line}` | `{matched_clean}` |")
    return "\n".join(lines)


def render_report(report: CheckReport, fmt: str = "terminal", color: bool = False) -> str:
    """Dispatch `CheckReport` rendering to the requested formatter."""
    if fmt == "terminal":
        return format_terminal(report, color=color)
    if fmt == "json":
        return format_json(report)
    if fmt == "github":
        return format_github(report)
    if fmt == "sarif":
        return format_sarif(report)
    if fmt == "markdown":
        return format_markdown(report)
    raise ValueError(f"Unsupported report format: {fmt!r}")
