"""Canonical claim-count and catalog-case consistency checker."""

from __future__ import annotations

import bisect
from pathlib import Path
import re
from typing import Sequence

from .models import CountConfig, Finding
from .normalize import fold_text, line_starts
from .registry import parse_catalog_cases  # noqa: F401  (re-exported for callers)

# Intentionally omits 'one' / 'bir' because indefinite articles create high false-positive rates.
NUMBER_WORDS: dict[str, int] = {
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "iki": 2,
    "üç": 3,
    "uc": 3,
    "dört": 4,
    "dort": 4,
    "beş": 5,
    "bes": 5,
    "altı": 6,
    "alti": 6,
    "yedi": 7,
    "sekiz": 8,
    "dokuz": 9,
    "on": 10,
    "on bir": 11,
    "on iki": 12,
    "on üç": 13,
    "on uc": 13,
    "on dört": 14,
    "on dort": 14,
    "on beş": 15,
    "on bes": 15,
    "on altı": 16,
    "on alti": 16,
    "on yedi": 17,
    "on sekiz": 18,
    "on dokuz": 19,
    "yirmi": 20,
}

NOUN_SPECS: tuple[tuple[str, str], ...] = (
    (r"retractions?\s*/\s*narrowings?", "combined"),
    (r"retractions?", "retractions"),
    (r"narrowings?", "narrowings"),
    (r"cases?", "cases"),
    (r"measurement[- ]failures?", "cases"),
    (r"geri ?çekme(?:den|si|nin|ler|leri)?", "retractions"),
    (r"geri ?cekme(?:den|si|nin|ler|leri)?", "retractions"),
    (r"geri ?çekilen(?:ler)?", "retractions"),
    (r"daraltma(?:lar|sı|ları|si|lari)?", "narrowings"),
    (r"vaka[a-zçğıöşü]{0,4}", "cases"),
    (r"ölçüm[- ]hata[a-zçğıöşü]{0,4}", "cases"),
)

_NUM_PAT = (
    "|".join(sorted((re.escape(k) for k in NUMBER_WORDS), key=len, reverse=True))
    + r"|\d{1,2}(?!\.\d)"
)
_NOUN_PAT = "|".join(f"(?:{p})" for p, _ in NOUN_SPECS)
# Allow at most one adjective token between count and noun so section prose does not bleed across.
_MODIFIER_PAT = r"(?:[a-zçğıöşü0-9'’-]+\s+){0,1}"
_COUNT_RE = re.compile(
    rf"(?<![§.#\d])\b({_NUM_PAT})\s+{_MODIFIER_PAT}({_NOUN_PAT})\b"
)

_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
_STRIKE_RE = re.compile(r"~~.*?~~", re.DOTALL)


def _blank_preserving_newlines(match: re.Match[str]) -> str:
    return "".join("\n" if ch == "\n" else " " for ch in match.group(0))


def _prepare_count_text(text: str) -> str:
    """Mask fenced code blocks and strikethrough spans while preserving line offsets."""
    masked = _FENCE_RE.sub(_blank_preserving_newlines, text)
    masked = _STRIKE_RE.sub(_blank_preserving_newlines, masked)
    return fold_text(masked)


def _resolve_noun_kind(noun: str) -> str | None:
    for pattern, kind in NOUN_SPECS:
        if re.fullmatch(pattern, noun):
            return kind
    return None


def _parse_number(token: str) -> int | None:
    if token.isdigit():
        return int(token)
    return NUMBER_WORDS.get(token)


def scan_text_for_counts(
    text: str,
    rel_path: str,
    canonical: dict[str, int],
    count_config: CountConfig,
) -> list[Finding]:
    """Check one Markdown document for count drift against canonical registry totals."""
    if not count_config.enabled or not text:
        return []

    rel_norm = rel_path.replace("\\", "/")
    exc_map = {
        (exc.file.replace("\\", "/"), fold_text(exc.phrase)): exc.reason
        for exc in count_config.exceptions
    }

    lines = text.splitlines()
    starts = line_starts(text)
    prepared = _prepare_count_text(text)
    findings: list[Finding] = []

    for match in _COUNT_RE.finditer(prepared):
        num_tok = match.group(1)
        noun_tok = match.group(2)
        kind = _resolve_noun_kind(noun_tok)
        if kind is None or kind not in canonical:
            continue

        reported = _parse_number(num_tok)
        expected = canonical[kind]
        if reported is None or reported == expected:
            continue

        phrase = f"{num_tok} {noun_tok}"
        if (rel_norm, phrase) in exc_map or (rel_norm, fold_text(match.group(0))) in exc_map:
            continue

        line_no = max(1, bisect.bisect_right(starts, match.start()))
        raw_snippet = lines[line_no - 1].strip() if 0 < line_no <= len(lines) else ""
        if "retraction-guard: ignore" in fold_text(raw_snippet):
            continue

        msg = (
            f"Reported {reported} {kind} ({match.group(0)!r}), "
            f"but canonical registry defines {expected} {kind}."
        )
        findings.append(
            Finding(
                rule_type="count-consistency",
                rule_id=f"canonical-{kind}",
                file=rel_norm,
                line=line_no,
                matched_text=text[match.start() : match.end()],
                message=msg,
                replacement=f"Update count to {expected} {kind} (derived from registry).",
                severity="error",
                snippet=raw_snippet,
            )
        )

    return findings


def scan_files_for_counts(
    root: Path | str,
    rel_files: Sequence[Path],
    canonical: dict[str, int],
    count_config: CountConfig,
) -> list[Finding]:
    """Check all discovered Markdown files under `root` for count drift."""
    if not count_config.enabled:
        return []
    root_path = Path(root)
    findings: list[Finding] = []
    for rel in rel_files:
        file_path = root_path / rel
        if not file_path.is_file():
            continue
        text = file_path.read_text(encoding="utf-8", errors="replace")
        findings.extend(scan_text_for_counts(text, rel.as_posix(), canonical, count_config))
    return findings
