PYTHON ?= python3

.PHONY: test lint demo demo-fail self-test stats clean

lint:
	$(PYTHON) -W error::SyntaxWarning -m compileall -q src tests

test:
	PYTHONPATH=src $(PYTHON) -m pytest tests/ -v

demo:
	PYTHONPATH=src $(PYTHON) -m retraction_guard check \
		--registry examples/ml-benchmark-paper/retractions.json \
		--root examples/ml-benchmark-paper

demo-fail:
	PYTHONPATH=src $(PYTHON) -m retraction_guard check \
		--registry examples/ml-benchmark-paper/retractions.json \
		--root examples/broken_demo || true

self-test:
	PYTHONPATH=src $(PYTHON) -m retraction_guard self-test \
		--registry examples/ml-benchmark-paper/retractions.json \
		--root examples/ml-benchmark-paper

stats:
	PYTHONPATH=src $(PYTHON) -m retraction_guard stats \
		--registry examples/ml-benchmark-paper/retractions.json \
		--root examples/ml-benchmark-paper

clean:
	rm -rf .pytest_cache build dist src/*.egg-info
	find . -name "__pycache__" -type d -exec rm -rf {} +
