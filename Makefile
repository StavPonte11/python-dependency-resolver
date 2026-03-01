.PHONY: install test test-fast lint fmt typecheck build release-test release clean cache-clear

install:
	pip install -e ".[dev]"

test:
	python -m pytest

test-fast:
	python -m pytest -x --no-header -q

lint:
	ruff check src/ tests/
	ruff format --check src/ tests/

fmt:
	ruff check --fix src/ tests/
	ruff format src/ tests/

typecheck:
	mypy src/dep_resolver

build: clean
	python -m build

release-test: build
	twine upload --repository testpypi dist/*

release: build
	twine upload dist/*

clean:
	rm -rf dist/ build/ *.egg-info src/*.egg-info
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true

cache-clear:
	dep-resolver cache clear
