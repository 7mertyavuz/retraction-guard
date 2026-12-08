# Changelog

## v0.1.0 (2026-12-08)

Initial release of `retraction-guard`:
- Zero-dependency Python `3.10+` stdlib implementation (`src/retraction_guard/`).
- Offset-mapped Markdown normalization with 1:1 Unicode/Turkish folding and multi-line wrap tracking.
- Table-row context isolation for residue scanning (including blockquote tables).
- Registry JSON schema (`schemas/retractions.schema.json`), vacuous-rule validation, `same_claim` de-duplication, and explicit `scan_disabled_reason` blind-spot reporting.
- Canonical count consistency checker supporting digits, English/Turkish number words, fenced-code/strikethrough masking, sequential catalog validation, and scoped exceptions.
- Bidirectional sabotage self-test engine (`self-test`) and drop-in pytest helpers (`assert_repo_clean`, `assert_sabotage_effective`).
- Five output reporters: `terminal`, `json`, `github`, `sarif` (`2.1.0`), and `markdown`.
- Composite GitHub Action (`action.yml`), `.pre-commit-hooks.yaml`, community health templates, and ML benchmark demo fixtures.
