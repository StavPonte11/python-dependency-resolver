.PHONY: install test lint fmt typecheck build release clean

# ── Setup ──────────────────────────────────────────────────────────────────────
install:
	pip install -e ".[dev,mcp]"

# ── Quality ────────────────────────────────────────────────────────────────────
test:
	pytest

test-fast:
	pytest --no-cov -q

test-live:
	pytest tests/test_integration.py -v --live

lint:
	ruff check src/ tests/
	mypy src/dep_resolver

fmt:
	ruff format src/ tests/
	ruff check --fix src/ tests/

typecheck:
	mypy src/dep_resolver

# ── Build & Publish ───────────────────────────────────────────────────────────
build: clean
	python -m build
	twine check dist/*

release-test: build
	twine upload --repository testpypi dist/*

release: build
	twine upload dist/*

# ── Misc ───────────────────────────────────────────────────────────────────────
clean:
	rm -rf dist/ build/ src/*.egg-info .mypy_cache .ruff_cache .pytest_cache
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

cache-clear:
	dep-resolver cache clear
