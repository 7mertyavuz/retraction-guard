"""Markdown-aware, locale-safe text normalization with original offset tracking."""

from __future__ import annotations

import bisect

# Explicit 1:1 folding table prevents locale-dependent expansion such as 'İ' -> 'i\u0307'.
_FOLD_TABLE = str.maketrans({
    "İ": "i",
    "I": "i",
    "ı": "i",
    "’": "'",
    "‘": "'",
    "´": "'",
    "“": '"',
    "”": '"',
    "\u00a0": " ",
})

# Formatting tokens stripped during matching so **bold**, ~~strike~~, and `code` match seamlessly,
# while still remaining visible in raw extracted context windows.
_STRIP_CHARS = frozenset("*~`\\")


def fold_text(text: str) -> str:
    """Fold typographic punctuation and case in a locale-safe 1:1 manner."""
    return text.translate(_FOLD_TABLE).lower()


def normalize_with_map(text: str) -> tuple[str, list[int]]:
    """Normalize text for pattern matching and return `(normalized_text, offset_map)`.

    `offset_map[i]` gives the exact character index in `text` from which
    `normalized_text[i]` originated. Consecutive whitespace (including newlines)
    collapses to a single ASCII space so claims split across line wraps still match.
    """
    out: list[str] = []
    omap: list[int] = []
    pending_ws = -1

    for idx, ch in enumerate(text):
        if ch in _STRIP_CHARS:
            continue
        if ch.isspace():
            if out:
                pending_ws = idx
            continue
        if pending_ws >= 0:
            out.append(" ")
            omap.append(pending_ws)
            pending_ws = -1
        folded = fold_text(ch)
        out.append(folded[0] if len(folded) > 1 else folded)
        omap.append(idx)

    return "".join(out), omap


def normalize_pattern(pattern: str) -> str:
    """Normalize a plain-text forbidden pattern using identical normalization rules."""
    norm, _ = normalize_with_map(pattern)
    return norm


def line_starts(text: str) -> list[int]:
    """Return 0-based character start offset of each line in `text`."""
    starts = [0]
    for idx, ch in enumerate(text):
        if ch == "\n":
            starts.append(idx + 1)
    return starts


def is_table_row(line: str) -> bool:
    """Return True for Markdown table rows, including those nested in blockquotes."""
    stripped = line.lstrip()
    while stripped.startswith(">"):
        stripped = stripped[1:].lstrip()
    return stripped.startswith("|")


def extract_context(
    lines: list[str],
    starts: list[int],
    start_off: int,
    end_off: int,
    window: int,
) -> tuple[str, int]:
    """Extract the context string around a match and its 1-based start line number.

    Table-row isolation: if the match lies within a single Markdown table row,
    only that row is returned so a `[RETRACTED]` label on a neighboring row never
    masks an unlabeled violation on the current row.
    """
    if not lines:
        return "", 1
    l0 = max(0, min(bisect.bisect_right(starts, start_off) - 1, len(lines) - 1))
    l1 = max(0, min(bisect.bisect_right(starts, end_off) - 1, len(lines) - 1))
    if l0 == l1 and is_table_row(lines[l0]):
        return lines[l0], l0 + 1
    lo = max(0, l0 - window)
    hi = min(len(lines), l1 + window + 1)
    return "\n".join(lines[lo:hi]), l0 + 1
