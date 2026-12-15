"""Tests for preserve-don't-erase unified diff generator and `retraction-guard fix` CLI."""

from __future__ import annotations

from pathlib import Path
import shutil

from retraction_guard.cli import main as cli_main
from retraction_guard.counts import scan_files_for_counts
from retraction_guard.fixer import apply_patches, generate_patches
from retraction_guard.registry import compute_canonical_counts, load_registry
from retraction_guard.residue import discover_markdown_files, scan_files_for_residue

REPO_ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_REG = REPO_ROOT / "examples" / "ml-benchmark-paper" / "retractions.json"
BROKEN_DEMO = REPO_ROOT / "examples" / "broken_demo"


def test_generate_patches_dry_run_and_apply(tmp_path: Path) -> None:
    work = tmp_path / "demo"
    shutil.copytree(BROKEN_DEMO, work)
    reg = load_registry(EXAMPLE_REG)
    canonical = compute_canonical_counts(reg, root=EXAMPLE_REG.parent)
    files = discover_markdown_files(work, reg.exempt_files)
    findings = list(scan_files_for_residue(work, files, reg))
    findings.extend(scan_files_for_counts(work, files, canonical, reg.count_config))

    patches = generate_patches(work, findings, reg, canonical)
    assert len(patches) == 1
    patch = patches[0]
    assert patch.applied_fixes >= 2
    assert "--- a/draft_paper.md" in patch.unified_diff
    assert "+++ b/draft_paper.md" in patch.unified_diff
    assert "~~" in patch.updated and "[RETRACTED]" in patch.updated
    assert "3 retractions" in patch.updated

    written = apply_patches(work, patches)
    assert written == 1
    # Re-scanning after apply should have fewer or zero findings
    remaining = list(scan_files_for_residue(work, files, reg))
    remaining.extend(scan_files_for_counts(work, files, canonical, reg.count_config))
    assert len(remaining) < len(findings)


def test_cli_fix_dry_run_vs_apply(tmp_path: Path, capsys) -> None:
    work = tmp_path / "demo_cli"
    shutil.copytree(BROKEN_DEMO, work)
    draft = work / "draft_paper.md"
    before = draft.read_text(encoding="utf-8")

    # Dry-run returns 1 and leaves file untouched
    rc_dry = cli_main(["fix", "--registry", str(EXAMPLE_REG), "--root", str(work)])
    assert rc_dry == 1
    assert draft.read_text(encoding="utf-8") == before
    out = capsys.readouterr().out
    assert "--- a/draft_paper.md" in out

    # Apply returns 0 and updates file
    rc_apply = cli_main(["fix", "--registry", str(EXAMPLE_REG), "--root", str(work), "--apply"])
    assert rc_apply == 0
    after = draft.read_text(encoding="utf-8")
    assert after != before
    assert "~~" in after and "[RETRACTED]" in after
