# Contributing to `retraction-guard`

Thank you for helping make technical and scientific documentation honest and verifiable!

## Local Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Verification Checks

Run these checks before opening a pull request:

```bash
python -W error::SyntaxWarning -m compileall -q src tests
pytest tests/ -v
retraction-guard check --registry examples/ml-benchmark-paper/retractions.json --root examples/ml-benchmark-paper
retraction-guard self-test --registry examples/ml-benchmark-paper/retractions.json --root examples/ml-benchmark-paper
```

## Design Rules

- Preserve zero runtime dependencies (Python `3.10+` standard library only under `src/retraction_guard/`).
- Add bidirectional positive + negative test coverage for every matcher or count-rule enhancement.
