# Design & Methodology Specification

`retraction-guard` grew out of recurring empirical documentation failure modes in long-running machine learning and hardware benchmark repositories. Every component solves a concrete bug class discovered in multi-document scientific editing.

## 1. Preserve-Don't-Erase Audit Philosophy

Deleting a falsified metric erases institutional memory and invites contributors (or AI coding assistants) to re-run or re-introduce the same mistake later. Instead, `retraction-guard` allows superseded claims to remain in prose, tables, and changelogs **if and only if** an explicit status marker appears in the matched context (for example `~~strikethrough~~`, `[RETRACTED]`, `[NARROWED]`, or `correction:`).

Inline exemptions (`<!-- retraction-guard: ignore -->`) are scoped to the exact matched line for documented meta-discussion or quoted historical counterexamples.

## 2. Offset-Mapped Normalization (`normalize.py`)

Plain substring searches miss claims formatted as `**2.03x** speedup` or wrapped across Markdown line breaks (`over 2x wall-clock\nspeedup`). Conversely, blindly normalizing text loses exact line numbers for CI annotations.

`normalize_with_map()` strips Markdown decoration (`*`, `~`, `` ` ``, `\`), collapses runs of whitespace (including `\n`) into single ASCII spaces, and applies 1:1 Unicode case folding (including Turkish `İ`/`I`/`ı` -> `i` and smart quotes) while maintaining an `offset_map[norm_idx] -> orig_idx` array. Every match maps back deterministically to the exact source line and raw snippet.

## 3. Table-Row Isolation (`extract_context`)

Evaluating a fixed `±N` line context window inside Markdown tables creates a subtle false-negative bug: a `[RETRACTED]` marker on row `k` falls inside the window of an unlabeled stale row `k+1`, hiding the leak.

When both endpoints of a match lie on the same Markdown table line (including blockquote tables `> | ... |`), `extract_context()` restricts context inspection strictly to that single row. Surrounding prose outside tables retains configurable `±context_lines` windows.

## 4. Vacuous-Rule Guard & Blind-Spot Accounting (`registry.py`)

A residue rule can become vacuous in two ways:
1. An allowed marker (e.g., `retracted`) appears inside a forbidden pattern (e.g., `retracted speedup 2x`), making every match auto-pass itself. `validate_registry()` rejects this structurally.
2. An overly generic claim cannot be matched without false positives and gets disabled (`scan: false`) silently. Disabling scanning requires an explicit `scan_disabled_reason`, and `coverage_stats()` surfaces unscanned entries in every CLI/JSON report.

## 5. Canonical Count Derivation vs. Methodology Catalogs (`counts.py`)

Count drift often comes from conflating distinct concepts under one word:
- **`retractions`**: falsified claims withdrawn and replaced (`same_claim: null`, `category: "retraction"`).
- **`narrowings`**: claims whose scope narrowed to specific protocols or regimes (`same_claim: null`, `category: "narrowing"`).
- **`cases`**: distinct failure classes tracked in a sequential catalog file (`## 1 · ...`, `## 2 · ...`), verified to have no numbering gaps (`1..N`).

Aliases (`same_claim` set) contribute pattern coverage without inflating retraction totals. Fenced code blocks (` ```...``` `) and strikethrough spans (`~~...~~`) are masked before scanning counts, and indefinite articles (`"one"` / `"bir"`) are intentionally omitted from `NUMBER_WORDS` to avoid prose noise.

## 6. Bidirectional Sabotage Verification (`sabotage.py`)

Passing `check` on an empty or overly narrow rule set proves nothing. `run_sabotage_suite()` verifies *discriminative power*:
1. Injects each active rule's pattern into plain prose -> asserts **FAIL**.
2. Wraps it in `**bold**` across a newline -> asserts **FAIL**.
3. Wraps it in `~~...~~ [RETRACTED]` -> asserts **PASS**.
4. Places it on row 2 beneath a `[RETRACTED]` row 1 in a table -> asserts **FAIL** on line 4.
5. Injects canonical vs drifted retraction counts -> asserts **PASS** vs **FAIL**.
