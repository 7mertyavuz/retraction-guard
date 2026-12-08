# Methodology Failure Catalog

Canonical count check verifies sequential numbering (`1..6`) across `6 cases` (`3 retractions`, `2 narrowings`).

## 1 · Unmatched Evaluator Batch Sizes
Comparing `B=1` CPU latency against `B=64` GPU latency produced an artificial speedup.

## 2 · Gradient Attribution vs Scan Order
Parallel associative scans compute exact reverse-mode BPTT gradients, not strictly local updates.

## 3 · Aggregated 2-Bit Weight Collapse
Small synthetic proxies tolerate 2-bit weights, whereas ImageNet-1k degrades by `-4.8%`.

## 4 · Proxy vs Hardware Scope Conflation
Synthetic ego-motion suppression demonstrates input-SynOps reduction cleanly without proving live flight DVS accuracy.

## 5 · Neighbor-Row Masking in Markdown Tables
Evaluating ±3 line windows around table rows allowed a `[RETRACTED]` tag on row `i` to hide an unlabeled stale claim on row `i+1`.

## 6 · Term Conflation in Manuscript Titles
Mixing retractions, scope narrowings, and methodology cases under one label caused four conflicting counts across repo docs.
