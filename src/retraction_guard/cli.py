"""Command-line interface for retraction-guard."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time
from typing import Sequence

from . import __version__
from .counts import scan_files_for_counts
from .fixer import apply_patches, generate_patches
from .models import CheckReport
from .registry import (
    compute_canonical_counts,
    coverage_stats,
    load_registry,
    scaffold_registry_dict,
    validate_registry,
)
from .reporters import render_report
from .residue import discover_markdown_files, scan_files_for_residue
from .sabotage import run_sabotage_suite


def _resolve_root(registry_path: Path, root_arg: str | None) -> Path:
    if root_arg is not None:
        return Path(root_arg).resolve()
    return registry_path.resolve().parent


def _load_and_validate(registry_arg: str) -> tuple[Path, object]:
    reg_path = Path(registry_arg).resolve()
    if not reg_path.is_file():
        print(f"ERROR: Registry file not found: {reg_path}", file=sys.stderr)
        raise SystemExit(2)
    try:
        reg = load_registry(reg_path)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        print(f"ERROR: Failed to parse registry {reg_path}: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc

    errors = validate_registry(reg)
    if errors:
        print("ERROR: Invalid retraction registry:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        raise SystemExit(2)
    return reg_path, reg


def _cmd_check(args: argparse.Namespace) -> int:
    t0 = time.perf_counter()
    reg_path, reg = _load_and_validate(args.registry)
    root = _resolve_root(reg_path, args.root)
    files = discover_markdown_files(root, reg.exempt_files)
    findings = list(scan_files_for_residue(root, files, reg))

    try:
        canonical = compute_canonical_counts(reg, root=root)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if not args.no_counts and reg.count_config.enabled:
        findings.extend(scan_files_for_counts(root, files, canonical, reg.count_config))

    findings.sort(key=lambda f: (f.file, f.line, f.rule_id))
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    report = CheckReport(
        findings=tuple(findings),
        scanned_files=tuple(p.as_posix() for p in files),
        canonical_counts=canonical,
        coverage=coverage_stats(reg),
        duration_ms=elapsed_ms,
    )
    use_color = (not args.no_color) and sys.stdout.isatty() and args.format == "terminal"
    rendered = render_report(report, fmt=args.format, color=use_color)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)

    return 0 if report.ok else 1


def _cmd_validate(args: argparse.Namespace) -> int:
    reg_path, reg = _load_and_validate(args.registry)
    cov = coverage_stats(reg)
    print(
        f"VALID: {reg_path} | entries={cov['total_entries']} "
        f"(primary={cov['primary_entries']}, scanned={cov['scanned_entries']}, "
        f"coverage={cov['coverage_pct']}%)"
    )
    return 0


def _cmd_self_test(args: argparse.Namespace) -> int:
    reg_path, reg = _load_and_validate(args.registry)
    root = _resolve_root(reg_path, args.root)
    try:
        sab = run_sabotage_suite(reg, root=root)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        payload = {
            "ok": sab.ok,
            "total": len(sab.cases),
            "passed": sum(1 for c in sab.cases if c.passed),
            "cases": [
                {"name": c.name, "passed": c.passed, "detail": c.detail}
                for c in sab.cases
            ],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        for c in sab.cases:
            tag = "PASS" if c.passed else "FAIL"
            print(f"[{tag}] {c.name}: {c.detail}")
        passed = sum(1 for c in sab.cases if c.passed)
        print(f"\nSABOTAGE SELF-TEST {'PASSED' if sab.ok else 'FAILED'}: {passed}/{len(sab.cases)} checks passed")

    return 0 if sab.ok else 1


def _cmd_stats(args: argparse.Namespace) -> int:
    reg_path, reg = _load_and_validate(args.registry)
    root = _resolve_root(reg_path, args.root)
    try:
        canonical = compute_canonical_counts(reg, root=root)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    cov = coverage_stats(reg)
    files = discover_markdown_files(root, reg.exempt_files)

    if args.format == "json":
        payload = {
            "canonical_counts": canonical,
            "coverage": cov,
            "markdown_files": len(files),
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print("Canonical Counts:")
        for k, v in canonical.items():
            print(f"  {k:12s}: {v}")
        print(f"Markdown Files Scanned: {len(files)}")
        print(
            f"Residue Scan Coverage : {cov['scanned_entries']}/{cov['total_entries']} "
            f"({cov['coverage_pct']}%)"
        )
        if cov["unscanned_ids"]:
            print(f"Explicit Blind Spots  : {', '.join(cov['unscanned_ids'])}")
    return 0


def _cmd_fix(args: argparse.Namespace) -> int:
    reg_path, reg = _load_and_validate(args.registry)
    root = _resolve_root(reg_path, args.root)
    files = discover_markdown_files(root, reg.exempt_files)
    findings = list(scan_files_for_residue(root, files, reg))

    try:
        canonical = compute_canonical_counts(reg, root=root)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if not args.no_counts and reg.count_config.enabled:
        findings.extend(scan_files_for_counts(root, files, canonical, reg.count_config))

    findings.sort(key=lambda f: (f.file, f.line, f.rule_id))
    patches = generate_patches(root, findings, reg, canonical)

    if not patches:
        print("OK: No fixable residue or count-drift violations found.")
        return 0

    diff_output = "\n".join(p.unified_diff.rstrip("\n") for p in patches)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(diff_output + "\n", encoding="utf-8")
    else:
        print(diff_output)

    total_fixes = sum(p.applied_fixes for p in patches)
    if args.apply:
        written = apply_patches(root, patches)
        print(f"\nAPPLIED: {total_fixes} fix(es) across {written} file(s).", file=sys.stderr)
        return 0

    print(
        f"\nDRY-RUN: {total_fixes} fix(es) proposed across {len(patches)} file(s). "
        "Re-run with --apply to write changes.",
        file=sys.stderr,
    )
    return 1


def _cmd_init(args: argparse.Namespace) -> int:
    out_path = Path(args.output)
    if out_path.exists() and not args.force:
        print(
            f"ERROR: Target already exists: {out_path} (pass --force to overwrite)",
            file=sys.stderr,
        )
        return 2
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(scaffold_registry_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Initialized starter registry at {out_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="retraction-guard",
        description="Catch unlabeled retracted claims and count drift across Markdown docs.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="Scan Markdown files for residue and count drift.")
    p_check.add_argument("--registry", required=True, help="Path to retractions JSON registry.")
    p_check.add_argument("--root", default=None, help="Repository root to scan (defaults to registry parent).")
    p_check.add_argument(
        "--format",
        choices=("terminal", "json", "github", "sarif", "markdown"),
        default="terminal",
        help="Output format (default: terminal).",
    )
    p_check.add_argument("--output", default=None, help="Optional file path to write rendered output.")
    p_check.add_argument("--no-counts", action="store_true", help="Skip canonical count consistency checks.")
    p_check.add_argument("--no-color", action="store_true", help="Disable ANSI colors in terminal output.")
    p_check.set_defaults(func=_cmd_check)

    p_val = sub.add_parser("validate", help="Validate registry schema and vacuous-rule safety.")
    p_val.add_argument("--registry", required=True, help="Path to retractions JSON registry.")
    p_val.set_defaults(func=_cmd_validate)

    p_sab = sub.add_parser(
        "self-test",
        help="Run bidirectional sabotage tests proving rules catch violations and pass labeled text.",
    )
    p_sab.add_argument("--registry", required=True, help="Path to retractions JSON registry.")
    p_sab.add_argument("--root", default=None, help="Optional root for catalog case lookup.")
    p_sab.add_argument("--format", choices=("terminal", "json"), default="terminal")
    p_sab.set_defaults(func=_cmd_self_test)

    p_stats = sub.add_parser("stats", help="Print canonical counts and residue scan coverage.")
    p_stats.add_argument("--registry", required=True, help="Path to retractions JSON registry.")
    p_stats.add_argument("--root", default=None, help="Optional root for markdown and catalog discovery.")
    p_stats.add_argument("--format", choices=("terminal", "json"), default="terminal")
    p_stats.set_defaults(func=_cmd_stats)

    p_fix = sub.add_parser(
        "fix",
        help="Generate reviewable unified diffs (or --apply) for residue & count violations.",
    )
    p_fix.add_argument("--registry", required=True, help="Path to retractions JSON registry.")
    p_fix.add_argument("--root", default=None, help="Repository root to scan (defaults to registry parent).")
    p_fix.add_argument("--apply", action="store_true", help="Write fixes to disk (default: dry-run diff only).")
    p_fix.add_argument("--output", default=None, help="Optional file path to write the unified diff.")
    p_fix.add_argument("--no-counts", action="store_true", help="Skip canonical count consistency fixes.")
    p_fix.set_defaults(func=_cmd_fix)

    p_init = sub.add_parser("init", help="Create a starter retractions.json registry.")
    p_init.add_argument("--output", default="retractions.json", help="Output JSON path (default: retractions.json).")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing file.")
    p_init.set_defaults(func=_cmd_init)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
