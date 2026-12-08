## Summary
Briefly describe your change.

## Checklist
- [ ] Zero third-party runtime dependencies under `src/retraction_guard/`
- [ ] `python -W error::SyntaxWarning -m compileall -q src tests` passes
- [ ] `pytest tests/ -v` passes
- [ ] Sabotage self-test passes on `examples/ml-benchmark-paper`
