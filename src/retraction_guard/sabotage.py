"""Bidirectional sabotage self-test suite proving rules actually discriminate pass vs fail."""

from __future__ import annotations

from pathlib import Path

from .counts import scan_text_for_counts
from .models import Registry, SabotageCase, SabotageReport
from .registry import compute_canonical_counts, validate_registry
from .residue import scan_text_for_residue


def _wrap_markdown_multiline(probe: str) -> str:
    words = probe.split()
    if len(words) >= 2:
        return f"**{words[0]}**\n{' '.join(words[1:])}"
    return f"**{probe}**"


def run_sabotage_suite(
    registry: Registry,
    root: Path | str | None = None,
) -> SabotageReport:
    """Run negative-injection and positive-label verification across every active rule."""
    cases: list[SabotageCase] = []

    val_errors = validate_registry(registry)
    cases.append(
        SabotageCase(
            name="registry-schema-and-vacuous-check",
            passed=(len(val_errors) == 0),
            detail=("Registry valid (no vacuous or blind-spot errors)." if not val_errors else "; ".join(val_errors)),
        )
    )

    label_tag = next(
        (m for m in registry.global_allowed_context if m not in ("~~",)),
        "[RETRACTED]",
    )

    for entry in registry.entries:
        if not entry.scan:
            continue
        if not entry.forbidden_patterns:
            cases.append(
                SabotageCase(
                    name=f"{entry.id}:regex-only-skip",
                    passed=True,
                    detail="Regex-only entry; substring sabotage probes skipped.",
                )
            )
            continue

        probe = entry.forbidden_patterns[0]
        label = label_tag if "~~" not in label_tag else "[RETRACTED]"

        # 1. Unlabeled prose injection must FAIL
        plain_doc = f"# Notes\n\nEarlier summary stated: {probe}.\n"
        f_plain = scan_text_for_residue(plain_doc, "sabotage_plain.md", registry)
        plain_hit = any(f.rule_id == entry.id for f in f_plain)
        cases.append(
            SabotageCase(
                name=f"{entry.id}:unlabeled-plain-leak",
                passed=plain_hit,
                detail=(
                    f"Caught unlabeled probe {probe!r}."
                    if plain_hit
                    else f"Failed to detect unlabeled probe {probe!r}."
                ),
            )
        )

        # 2. Bold + newline-wrapped injection must still FAIL
        wrapped_doc = f"# Notes\n\nSummary: {_wrap_markdown_multiline(probe)} in runs.\n"
        f_wrap = scan_text_for_residue(wrapped_doc, "sabotage_wrapped.md", registry)
        wrap_hit = any(f.rule_id == entry.id for f in f_wrap)
        cases.append(
            SabotageCase(
                name=f"{entry.id}:markdown-multiline-leak",
                passed=wrap_hit,
                detail=(
                    "Caught Markdown-wrapped multi-line probe."
                    if wrap_hit
                    else "Failed to detect Markdown-wrapped multi-line probe."
                ),
            )
        )

        # 3. Strikethrough + explicit tag on identical prose must PASS
        labeled_doc = f"# Notes\n\nEarlier summary stated: ~~{probe}~~ [{label.strip('[]')}].\n"
        f_lbl = scan_text_for_residue(labeled_doc, "sabotage_labeled.md", registry)
        lbl_ok = not any(f.rule_id == entry.id for f in f_lbl)
        cases.append(
            SabotageCase(
                name=f"{entry.id}:labeled-strikethrough-passes",
                passed=lbl_ok,
                detail=(
                    "Properly labeled strikethrough claim passed."
                    if lbl_ok
                    else f"False positive on labeled claim ({len(f_lbl)} findings)."
                ),
            )
        )

        # 4. Table-row neighbor isolation: neighboring [RETRACTED] row must NOT mask line 2
        table_doc = (
            "| Claim | Status |\n"
            "| :--- | :--- |\n"
            f"| Prior claim | {label} |\n"
            f"| {probe} | Active |\n"
        )
        f_tbl = scan_text_for_residue(table_doc, "sabotage_table.md", registry)
        tbl_hit = any(f.rule_id == entry.id and f.line == 4 for f in f_tbl)
        cases.append(
            SabotageCase(
                name=f"{entry.id}:table-row-isolation",
                passed=tbl_hit,
                detail=(
                    "Caught unlabeled table row despite adjacent retracted row."
                    if tbl_hit
                    else "Neighboring row masked unlabeled table violation on line 4."
                ),
            )
        )

    canonical = compute_canonical_counts(registry, root=Path(root) if root else None)
    if registry.count_config.enabled and canonical.get("retractions", 0) > 0:
        true_n = canonical["retractions"]
        wrong_n = true_n + 2

        bad_cnt_doc = f"# Overview\n\nThis study documents {wrong_n} retractions.\n"
        f_cnt_bad = scan_text_for_counts(
            bad_cnt_doc, "sabotage_count_bad.md", canonical, registry.count_config
        )
        cases.append(
            SabotageCase(
                name="count-consistency:detects-drift",
                passed=(len(f_cnt_bad) >= 1),
                detail=(
                    f"Caught drifted count {wrong_n} vs canonical {true_n}."
                    if f_cnt_bad
                    else f"Failed to detect drifted count {wrong_n} vs {true_n}."
                ),
            )
        )

        ok_cnt_doc = f"# Overview\n\nThis study documents {true_n} retractions.\n"
        f_cnt_ok = scan_text_for_counts(
            ok_cnt_doc, "sabotage_count_ok.md", canonical, registry.count_config
        )
        cases.append(
            SabotageCase(
                name="count-consistency:accepts-canonical",
                passed=(len(f_cnt_ok) == 0),
                detail=(
                    f"Accepted canonical count {true_n}."
                    if not f_cnt_ok
                    else f"False positive on canonical count {true_n}."
                ),
            )
        )

    return SabotageReport(cases=tuple(cases))
