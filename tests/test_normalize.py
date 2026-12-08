"""Tests for Markdown-aware text normalization and table-row context isolation."""

from retraction_guard.normalize import (
    extract_context,
    fold_text,
    is_table_row,
    line_starts,
    normalize_pattern,
    normalize_with_map,
)


def test_turkish_and_typographic_folding():
    raw = "DÜZELTİLDİ — ‘It’s “FIXED”’ İ/I/ı"
    folded = fold_text(raw)
    assert folded == "duzeltildi — 'it's \"fixed\"' i/i/i" or folded.endswith("'it's \"fixed\"' i/i/i")
    assert "i/i/i" in folded


def test_normalize_strips_markdown_and_tracks_exact_offsets():
    raw = "Hello **BPTT-free**\n`local` ~~learning~~!"
    norm, omap = normalize_with_map(raw)
    assert norm == "hello bptt-free local learning!"

    idx = norm.index("bptt-free local")
    orig_start = omap[idx]
    orig_end = omap[idx + len("bptt-free local") - 1]
    snippet = raw[orig_start : orig_end + 1]
    assert "BPTT-free" in snippet
    assert "local" in snippet


def test_normalize_pattern_matches_wrapped_text():
    raw = "Our **over  2x\n  wall-clock\tspeedup** persists."
    norm, _ = normalize_with_map(raw)
    assert normalize_pattern("over 2x wall-clock speedup") in norm


def test_table_row_detection_and_context_isolation():
    assert is_table_row("| a | b |")
    assert is_table_row("  > | a | b |")
    assert not is_table_row("Regular prose sentence.")

    doc = (
        "| Claim | Status |\n"
        "| :--- | :--- |\n"
        "| Old claim A | `[RETRACTED]` |\n"
        "| Old claim B | Active |\n"
        "\n"
        "Paragraph outside table.\n"
    )
    lines = doc.splitlines()
    starts = line_starts(doc)

    # Match on row 4 (index 3) must isolate ONLY row 4, never picking up [RETRACTED] from row 3.
    pos = doc.index("Old claim B")
    ctx, line_no = extract_context(lines, starts, pos, pos + len("Old claim B") - 1, window=3)
    assert line_no == 4
    assert "[RETRACTED]" not in ctx
    assert ctx == "| Old claim B | Active |"

    # Match in paragraph uses +/- window lines.
    p_pos = doc.index("Paragraph")
    p_ctx, p_line = extract_context(lines, starts, p_pos, p_pos + 5, window=2)
    assert p_line == 6
    assert "Old claim B" in p_ctx
