"""Tests for registry schema validation, vacuous guards, and residue scanning."""

from retraction_guard.models import ClaimEntry, CountConfig, Registry
from retraction_guard.registry import compute_canonical_counts, coverage_stats, validate_registry
from retraction_guard.residue import discover_markdown_files, scan_text_for_residue


def _make_registry(*entries: ClaimEntry, exempt_files: tuple[str, ...] = ()) -> Registry:
    return Registry(
        entries=entries,
        global_allowed_context=("~~", "[retracted]", "retracted", "was wrong"),
        exempt_files=exempt_files,
        count_config=CountConfig(enabled=True, max_exceptions=2),
    )


def test_validate_rejects_vacuous_rule_and_silent_blind_spot():
    vacuous_entry = ClaimEntry(
        id="vacuous-claim",
        category="retraction",
        claim="Claim containing an allowed marker inside forbidden pattern.",
        replacement="Use non-overlapping forbidden pattern.",
        forbidden_patterns=("retracted claim x",),
        scan=True,
    )
    blind_entry = ClaimEntry(
        id="blind-claim",
        category="narrowing",
        claim="Disabled without justification.",
        replacement="N/A",
        forbidden_patterns=(),
        scan=False,
        scan_disabled_reason="",
    )
    reg = _make_registry(vacuous_entry, blind_entry)
    errors = validate_registry(reg)
    assert any("vacuous rule" in err for err in errors)
    assert any("scan_disabled_reason" in err for err in errors)


def test_validate_enforces_unique_ids_and_same_claim_target():
    e1 = ClaimEntry(
        id="dup",
        category="retraction",
        claim="Primary",
        replacement="Fix",
        forbidden_patterns=("old metric",),
    )
    e2 = ClaimEntry(
        id="dup",
        category="retraction",
        claim="Duplicate ID",
        replacement="Fix",
        forbidden_patterns=("older metric",),
    )
    alias_bad = ClaimEntry(
        id="bad-alias",
        category="retraction",
        claim="Alias pointing nowhere",
        replacement="Fix",
        forbidden_patterns=("alias metric",),
        same_claim="missing-id",
    )
    errors = validate_registry(_make_registry(e1, e2, alias_bad))
    assert any("Duplicate entry id" in err for err in errors)
    assert any("missing-id" in err for err in errors)


def test_same_claim_alias_is_scanned_without_double_counting():
    primary = ClaimEntry(
        id="p1",
        category="retraction",
        claim="Primary wrong speedup",
        replacement="1.05x",
        forbidden_patterns=("2.0x speedup",),
    )
    alias = ClaimEntry(
        id="p1-alias",
        category="retraction",
        claim="Alias phrasing",
        replacement="1.05x",
        forbidden_patterns=("double throughput",),
        same_claim="p1",
    )
    disabled = ClaimEntry(
        id="n1",
        category="narrowing",
        claim="Manual check only",
        replacement="Scoped",
        forbidden_patterns=(),
        scan=False,
        scan_disabled_reason="Too generic for regex.",
    )
    reg = _make_registry(primary, alias, disabled)
    assert validate_registry(reg) == []

    counts = compute_canonical_counts(reg)
    assert counts == {"retractions": 1, "narrowings": 1, "combined": 2}

    cov = coverage_stats(reg)
    assert cov["total_entries"] == 3
    assert cov["primary_entries"] == 2
    assert cov["scanned_entries"] == 2
    assert cov["unscanned_ids"] == ["n1"]

    findings = scan_text_for_residue("We obtain double throughput here.", "README.md", reg)
    assert len(findings) == 1
    assert findings[0].rule_id == "p1-alias"


def test_residue_scanner_supports_regex_inline_ignore_and_blockquote_tables():
    entry = ClaimEntry(
        id="ssm-local",
        category="retraction",
        claim="Local SSM phrasing",
        replacement="Reverse-mode adjoint",
        forbidden_patterns=("bptt-free ssm",),
        forbidden_regex=(r"ssm2[^|]{0,20}local base",),
    )
    reg = _make_registry(entry)

    md = (
        "> | Variant | Note |\n"
        "> | :--- | :--- |\n"
        "> | V1 | Deprecated `[RETRACTED]` |\n"
        "> | V2 | Uses ssm2 as local base |\n"
        "\n"
        "Ignored historical quote: bptt-free ssm <!-- retraction-guard: ignore -->\n"
    )
    findings = scan_text_for_residue(md, "docs/notes.md", reg)
    assert len(findings) == 1
    assert findings[0].line == 4
    assert findings[0].rule_id == "ssm-local"


def test_discover_markdown_files_honors_exempt_patterns(tmp_path):
    (tmp_path / "README.md").write_text("# Root\n", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "summary.md").write_text("# Summary\n", encoding="utf-8")
    (tmp_path / "docs" / "draft_prompt.md").write_text("# Prompt\n", encoding="utf-8")

    files = discover_markdown_files(tmp_path, exempt_patterns=("docs/*_prompt.md",))
    assert [f.as_posix() for f in files] == ["README.md", "docs/summary.md"]
