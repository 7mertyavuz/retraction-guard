"""Safe, reviewable preserve-don't-erase Markdown diff generator for retraction-guard.

Produces unified diffs that:
- Wrap unlabeled retraction/narrowing residue in ``~~...~~ [RETRACTED]`` / ``[NARROWED]``
  (preserving audit transparency instead of silently deleting history).
- Update stale canonical count phrases (e.g. ``7 retractions`` -> ``3 retractions``)
  using the registry's canonical counts.

All operations default to dry-run diff generation; files are modified only when
``apply=True`` is explicitly requested.
"""

from __future__ import annotations

from dataclasses import dataclass
import difflib
from pathlib import Path
import re
from typing import Iterable

from .models import Finding, Registry


@dataclass(frozen=True)
class FilePatch:
    """Proposed reviewable patch for a single Markdown file."""

    file: str
    original: str
    updated: str
    unified_diff: str
    applied_fixes: int


_COUNT_DIGIT_RE = re.compile(r"\b(\d+)\b")


def _category_tag(reg: Registry, rule_id: str) -> str:
    for entry in reg.entries:
        if entry.id == rule_id:
            return "[NARROWED]" if entry.category == "narrowing" else "[RETRACTED]"
    return "[RETRACTED]"


def _fix_line_for_finding(
    line: str,
    finding: Finding,
    reg: Registry,
    canonical_counts: dict[str, int],
) -> tuple[str, bool]:
    """Apply a single conservative preserve-don't-erase transformation to one line."""
    if finding.rule_type == "retraction-residue":
        target = finding.matched_text.strip()
        if not target:
            return line, False
        idx = line.lower().find(target.lower())
        if idx == -1:
            return line, False
        original_span = line[idx : idx + len(target)]
        if "~~" in original_span:
            return line, False
        tag = _category_tag(reg, finding.rule_id)
        replacement_note = f" *(see registry: `{finding.rule_id}`)*" if not finding.replacement else ""
        updated = (
            line[:idx]
            + f"~~{original_span}~~ {tag}{replacement_note}"
            + line[idx + len(target) :]
        )
        return updated, True

    if finding.rule_type == "count-consistency":
        # rule_id is e.g. "canonical-retractions", "canonical-narrowings", "canonical-combined", "canonical-cases"
        key = finding.rule_id.removeprefix("canonical-")
        canonical_val = canonical_counts.get(key)
        if canonical_val is None:
            return line, False
        phrase = finding.matched_text.strip()
        if not phrase:
            return line, False
        idx = line.lower().find(phrase.lower())
        if idx == -1:
            return line, False
        original_span = line[idx : idx + len(phrase)]
        if _COUNT_DIGIT_RE.search(original_span):
            fixed_span = _COUNT_DIGIT_RE.sub(str(canonical_val), original_span, count=1)
        else:
            # Word number like "seven retractions" -> replace first token with canonical digit
            parts = original_span.split(None, 1)
            if len(parts) == 2:
                fixed_span = f"{canonical_val} {parts[1]}"
            else:
                return line, False
        if fixed_span == original_span:
            return line, False
        updated = line[:idx] + fixed_span + line[idx + len(phrase) :]
        return updated, True

    return line, False


def generate_patches(
    root: Path,
    findings: Iterable[Finding],
    reg: Registry,
    canonical_counts: dict[str, int],
) -> list[FilePatch]:
    """Generate reviewable unified diffs for all files with fixable findings."""
    by_file: dict[str, list[Finding]] = {}
    for f in findings:
        by_file.setdefault(f.file, []).append(f)

    patches: list[FilePatch] = []
    for rel_file, file_findings in sorted(by_file.items()):
        path = root / rel_file
        if not path.is_file():
            continue
        original = path.read_text(encoding="utf-8")
        lines = original.splitlines(keepends=True)
        applied = 0

        # Apply findings in deterministic line order; multiple findings on same line are applied sequentially
        for f in sorted(file_findings, key=lambda x: (x.line, x.rule_id)):
            line_idx = f.line - 1
            if 0 <= line_idx < len(lines):
                ending = "\r\n" if lines[line_idx].endswith("\r\n") else ("\n" if lines[line_idx].endswith("\n") else "")
                body = lines[line_idx][: len(lines[line_idx]) - len(ending)] if ending else lines[line_idx]
                new_body, changed = _fix_line_for_finding(body, f, reg, canonical_counts)
                if changed:
                    lines[line_idx] = new_body + ending
                    applied += 1

        updated = "".join(lines)
        if applied > 0 and updated != original:
            diff_lines = difflib.unified_diff(
                original.splitlines(keepends=True),
                updated.splitlines(keepends=True),
                fromfile=f"a/{rel_file}",
                tofile=f"b/{rel_file}",
            )
            patches.append(
                FilePatch(
                    file=rel_file,
                    original=original,
                    updated=updated,
                    unified_diff="".join(diff_lines),
                    applied_fixes=applied,
                )
            )
    return patches


def apply_patches(root: Path, patches: Iterable[FilePatch]) -> int:
    """Write generated patches to disk and return number of updated files."""
    written = 0
    for patch in patches:
        target = root / patch.file
        target.write_text(patch.updated, encoding="utf-8")
        written += 1
    return written
