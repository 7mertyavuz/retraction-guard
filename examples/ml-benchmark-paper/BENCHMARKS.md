# Benchmark Audit Table

All historical results remain documented inline with strikethrough and status markers rather than silently deleted.

| Claim | Measured Reality | Status |
| :--- | :--- | :--- |
| ~~2.03x speedup~~ (`B=1` vs `B=64`) | `1.06x` at matched batch size `B=64` | `[RETRACTED]` |
| ~~BPTT-free local learning~~ on scan path | Exact reverse-mode adjoint via parallel scan | `[RETRACTED]` |
| ~~Zero accuracy loss at 2-bit on ImageNet~~ | Lossless floor is `4-bit` weights / `8-bit` state | `[RETRACTED]` |
| `4-bit` quantized inference energy | `-52.8%` SynOps energy on synthetic DVS proxy | `[NARROWED]` |

Summary: `3 retractions` and `2 narrowings` verified across `6 cases`.
