# Edge-AI Benchmark Study (Clean Reference Repo)

This example research repository demonstrates how `retraction-guard` preserves honest audit history alongside corrected metrics.

- **Audited ledger:** `3 retractions`, `2 narrowings` (`5 retractions/narrowings` total), and `6 cases` cataloged in [`METHODOLOGY_CATALOG.md`](METHODOLOGY_CATALOG.md).

## Headline Notes

- Earlier claim ~~over 2x wall-clock speedup~~ **[RETRACTED]** resulted from comparing batch `B=1` against `B=64`. With matched batches (`B=64`), throughput improvement is `1.06x`.
- Aerial event-camera suppression results are explicitly **[NARROWED]** to controlled synthetic ego-motion data; ~~proven on live flight DVS hardware~~ is tracked as future hardware work.
