"""Retraction residue scanner with Markdown normalization and table-row isolation."""

from __future__ import annotations

import fnmatch
import os
from pathlib import Path
import re
import subprocess
from typing import Sequence

from .models import Finding, Registry
from .normalize import (
    extract_context,
    fold_text,
    line_starts,
    normalize_pattern,
    normalize_with_map,
)

DEFAULT_IGNORE_DIRS = frozenset({
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    "build",
    "dist",
    ".pytest_cache",
})

INLINE_IGNORE_MARKER = "retraction-guard: ignore"


def _is_exempt(rel_posix: str, exempt_patterns: Sequence[str]) -> bool:
    return any(fnmatch.fnmatch(rel_posix, pat) for pat in exempt_patterns)


def discover_markdown_files(
    root: Path | str,
    exempt_patterns: Sequence[str] = (),
) -> list[Path]:
    """Discover Markdown files under `root`, using `git ls-files` at git roots."""
    root_path = Path(root).resolve()
    candidates: list[str] | None = None

    if (root_path / ".git").exists():
        try:
            proc = subprocess.run(
                [
                    "git",
                    "-c",
                    "core.quotepath=false",
                    "ls-files",
                    "--cached",
                    "--others",
                    "--exclude-standard",
                    "*.md",
                ],
                cwd=root_path,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
                check=False,
            )
            if proc.returncode == 0:
                candidates = [
                    line.strip()
                    for line in proc.stdout.splitlines()
                    if line.strip() and (root_path / line.strip()).is_file()
                ]
        except (OSError, subprocess.SubprocessError):
            candidates = None

    if candidates is None:
        walked: list[str] = []
        for dirpath, dirnames, filenames in os.walk(root_path):
            dirnames[:] = [d for d in sorted(dirnames) if d not in DEFAULT_IGNORE_DIRS]
            for fn in sorted(filenames):
                if fn.lower().endswith(".md"):
                    rel = (Path(dirpath) / fn).relative_to(root_path).as_posix()
                    walked.append(rel)
        candidates = walked

    filtered = [
        Path(p)
        for p in sorted(set(candidates))
        if not _is_exempt(p.replace("\\", "/"), exempt_patterns)
    ]
    return filtered


def _find_substring_spans(haystack: str, needle: str) -> list[tuple[int, int]]:
    if not needle:
        return []
    spans: list[tuple[int, int]] = []
    start = 0
    step = len(needle)
    while True:
        idx = haystack.find(needle, start)
        if idx < 0:
            break
        spans.append((idx, idx + step))
        start = idx + step
    return spans


def scan_text_for_residue(text: str, rel_path: str, registry: Registry) -> list[Finding]:
    """Scan a single Markdown document for unlabeled retracted/narrowed claims."""
    if not text:
        return []

    norm_text, omap = normalize_with_map(text)
    if not norm_text:
        return []

    lines = text.splitlines()
    starts = line_starts(text)
    findings: list[Finding] = []
    seen_keys: set[tuple[str, int]] = set()
    global_folded = [fold_text(c) for c in registry.global_allowed_context]

    for entry in registry.entries:
        if not entry.scan:
            continue

        allowed = global_folded + [fold_text(c) for c in entry.allowed_context]
        norm_spans: list[tuple[int, int]] = []

        for pat in entry.forbidden_patterns:
            npat = normalize_pattern(pat)
            norm_spans.extend(_find_substring_spans(norm_text, npat))

        for rx in entry.forbidden_regex:
            for match in re.finditer(rx, norm_text, flags=re.IGNORECASE):
                if match.end() > match.start():
                    norm_spans.append((match.start(), match.end()))

        for ns, ne in norm_spans:
            if ns >= len(omap) or ne - 1 >= len(omap):
                continue
            orig_start = omap[ns]
            orig_end = omap[ne - 1]
            ctx, line_no = extract_context(
                lines, starts, orig_start, orig_end, entry.context_lines
            )
            matched_line = lines[line_no - 1] if 0 < line_no <= len(lines) else ""
            if INLINE_IGNORE_MARKER in fold_text(matched_line):
                continue

            folded_ctx = fold_text(ctx)
            if any(marker in folded_ctx for marker in allowed):
                continue

            dedup_key = (entry.id, line_no)
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            raw_match = " ".join(text[orig_start : orig_end + 1].split())
            msg = (
                f"Matched unlabeled {entry.category} pattern '{raw_match}' "
                f"with no allowed retraction/narrowing marker in context."
            )
            findings.append(
                Finding(
                    rule_type="retraction-residue",
                    rule_id=entry.id,
                    file=rel_path.replace("\\", "/"),
                    line=line_no,
                    matched_text=raw_match,
                    message=msg,
                    replacement=entry.replacement,
                    severity="error",
                    snippet=matched_line.strip(),
                )
            )

    return sorted(findings, key=lambda f: (f.file, f.line, f.rule_id))


def scan_files_for_residue(
    root: Path | str,
    rel_files: Sequence[Path],
    registry: Registry,
) -> list[Finding]:
    """Scan all discovered Markdown files under `root` for retraction residue."""
    root_path = Path(root)
    all_findings: list[Finding] = []
    for rel in rel_files:
        file_path = root_path / rel
        if not file_path.is_file():
            continue
        text = file_path.read_text(encoding="utf-8", errors="replace")
        all_findings.extend(scan_text_for_residue(text, rel.as_posix(), registry))
    return all_findings
