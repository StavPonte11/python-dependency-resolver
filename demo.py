#!/usr/bin/env python3
"""dep-resolver demo runner -- zero-install standalone runner + test runner.

Requires only `packaging` (ships with pip). No pytest, no httpx, no resolvelib needed.

Usage:
    python demo.py               # Run tests + 5 resolution demos
    python demo.py --tests       # Tests only
    python demo.py --resolve path/to/requirements.txt   # Resolve a file
"""

from __future__ import annotations

import importlib
import inspect
import os
import re
import sys
import traceback
import types
from pathlib import Path

# Make src importable without install
sys.path.insert(0, str(Path(__file__).parent / "src"))


# =============================================================================
# Minimal pytest shim
# =============================================================================
class _Marker:
    def __init__(self, name, args=(), kwargs=None):
        self.name = name
        self.args = args
        self.kwargs = kwargs or {}

class _MarkDecorator:
    def __init__(self, name):
        self.name = name

    def __call__(self, *args, **kwargs):
        if len(args) == 1 and callable(args[0]) and not kwargs:
            # @pytest.mark.something applied directly
            fn = args[0]
            if not hasattr(fn, 'pytestmark'):
                fn.pytestmark = []
            fn.pytestmark.append(_Marker(self.name))
            return fn
        # @pytest.mark.parametrize("args", [...]) etc.
        def decorator(fn):
            if not hasattr(fn, 'pytestmark'):
                fn.pytestmark = []
            fn.pytestmark.append(_Marker(self.name, args, kwargs))
            if self.name == "parametrize" and len(args) >= 2:
                if not hasattr(fn, '_cases'):
                    fn._cases = []
                fn._cases.extend(args[1])
            return fn
        return decorator

class _MarkNamespace:
    def __getattr__(self, name):
        return _MarkDecorator(name)

class _Raises:
    def __init__(self, exc_type):
        self.exc_type = exc_type
        self.value = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is None:
            raise AssertionError(f"Expected {self.exc_type.__name__} but no exception was raised")
        if issubclass(exc_type, self.exc_type):
            self.value = exc_val
            return True
        return False

class _FixtureRequest:
    pass

# Build the pytest shim module
_pytest_mod = types.ModuleType("pytest")
_pytest_mod.mark = _MarkNamespace()
_pytest_mod.raises = _Raises
_pytest_mod.fixture = lambda *a, **kw: (lambda fn: fn) if not a or not callable(a[0]) else a[0]
_pytest_mod.FixtureRequest = _FixtureRequest
sys.modules["pytest"] = _pytest_mod


# =============================================================================
# Test runner
# =============================================================================
def run_tests() -> tuple[int, int]:
    """Run all tests, return (passed, failed)."""
    passed = 0
    failed = 0
    failures: list[str] = []

    test_files = [
        "tests.test_parser",
        "tests.test_requirements_txt",
        "tests.test_pyproject_toml",
        "tests.test_resolver",
    ]

    # Ensure tests directory is a package
    tests_init = Path(__file__).parent / "tests" / "__init__.py"
    if not tests_init.exists():
        tests_init.write_text("", encoding="utf-8")

    for mod_name in test_files:
        try:
            mod = importlib.import_module(mod_name)
        except Exception as e:
            print(f"  FAIL: Failed to import {mod_name}: {e}")
            failed += 1
            failures.append(f"IMPORT {mod_name}: {e}")
            continue

        for cls_name, cls in inspect.getmembers(mod, inspect.isclass):
            if not cls_name.startswith("Test"):
                continue

            instance = cls()
            # Call setup fixture if present
            setup_method = getattr(instance, 'setup', None)

            for method_name, method in inspect.getmembers(instance, inspect.ismethod):
                if not method_name.startswith("test_"):
                    continue

                # Handle parametrized tests
                raw_fn = getattr(cls, method_name, None)
                cases = getattr(raw_fn, '_cases', None) if raw_fn else None

                if cases:
                    for case in cases:
                        test_id = f"{cls_name}.{method_name}[{case}]"
                        try:
                            if setup_method:
                                setup_method()
                            if isinstance(case, tuple):
                                method(*case)
                            else:
                                method(case)
                            passed += 1
                        except Exception as e:
                            failed += 1
                            failures.append(f"{test_id}: {e}")
                            if os.environ.get("VERBOSE"):
                                traceback.print_exc()
                else:
                    test_id = f"{cls_name}.{method_name}"
                    try:
                        if setup_method:
                            setup_method()
                        # Check if method needs fixtures
                        sig = inspect.signature(method)
                        params = list(sig.parameters.keys())
                        kwargs = {}
                        if 'sample_result' in params:
                            # Build sample result for formatter tests
                            from dep_resolver.models import ResolutionResult, ResolvedPackage
                            kwargs['sample_result'] = ResolutionResult(
                                resolved=[
                                    ResolvedPackage(name="requests", version="2.32.3",
                                        specifier_used=">=2.28", extras=[], marker=None, is_direct=True),
                                    ResolvedPackage(name="flask", version="3.0.3",
                                        specifier_used=">=2.0,<4.0", extras=[], marker=None, is_direct=True),
                                    ResolvedPackage(name="certifi", version="2024.6.2",
                                        specifier_used="", extras=[], marker=None, is_direct=False),
                                    ResolvedPackage(name="werkzeug", version="3.0.3",
                                        specifier_used="", extras=[], marker=None, is_direct=False),
                                ],
                                conflicts=[], warnings=[],
                                passthrough=["git+https://github.com/org/pkg.git#egg=pkg"],
                                python_version="3.11", platform="linux",
                            )
                        method(**kwargs)
                        passed += 1
                    except Exception as e:
                        failed += 1
                        failures.append(f"{test_id}: {e}")
                        if os.environ.get("VERBOSE"):
                            traceback.print_exc()

    print(f"\n{'='*60}")
    print(f"Test results: passed={passed} failed={failed} total={passed+failed}")
    if failures:
        print(f"\nFailures:")
        for f in failures[:20]:
            print(f"  FAIL: {f}")
        if len(failures) > 20:
            print(f"  ... and {len(failures)-20} more")
    else:
        print("[OK] All tests passed!")
    return passed, failed


# =============================================================================
# Demo resolutions
# =============================================================================
def run_demos() -> None:
    """Run 5 demo resolution scenarios using mock data."""
    from dep_resolver.models import ParsedRequirement, ResolverConfig
    from dep_resolver.resolver.resolver_stdlib import resolve_dependencies
    from dep_resolver.resolver.pypi_client_mock import PyPIClient as MockClient
    from dep_resolver.output.formatter import format_diff

    def make_req(name, spec=""):
        norm = re.sub(r"[-_.]+", "-", name).lower()
        return ParsedRequirement(name=norm, raw_name=name, specifier=spec,
                                  extras=[], marker=None)

    demos = [
        ("1. Simple web stack", [
            make_req("requests", ">=2.28"),
            make_req("flask", ">=2.0,<4.0"),
            make_req("click", ">=8.0"),
        ], ResolverConfig()),

        ("2. Diamond dependency", [
            make_req("flask", ">=3.0"),
            make_req("requests", ">=2.31"),
            make_req("rich", ">=13.0"),
        ], ResolverConfig()),

        ("3. Version range narrowing", [
            make_req("numpy", ">=1.24,<1.26"),
            make_req("sqlalchemy", ">=2.0"),
            make_req("pytest", ">=7.0"),
        ], ResolverConfig()),

        ("4. Platform markers (Python 3.11, Linux)", [
            make_req("click"),
            make_req("celery"),
            make_req("redis"),
            make_req("python-dotenv"),
        ], ResolverConfig(python_version="3.11", platform="linux")),

        ("5. pyproject.toml input", None, None),  # Special case
    ]

    for title, reqs, config in demos:
        print(f"\n{'='*60}")
        print(f"Demo {title}")
        print(f"{'='*60}")

        if title.startswith("5."):
            # Parse pyproject.toml fixture
            from dep_resolver.parser.pyproject_toml import parse_pyproject_toml
            fixture = Path(__file__).parent / "tests" / "fixtures" / "pyproject_pep621_minimal.toml"
            reqs, rp = parse_pyproject_toml(fixture)
            config = ResolverConfig()
            print(f"Parsed {len(reqs)} requirements from pyproject.toml")

        print(f"Input: {[f'{r.name}{r.specifier}' for r in reqs]}")

        result = resolve_dependencies(reqs, config, _client_class=MockClient)
        output = format_diff(reqs, result, color=False)
        print(output)
        print(f"Resolved {len(result.resolved)} packages")
        assert len(result.resolved) > 0, f"Demo {title} resolved 0 packages!"


# =============================================================================
# Resolve a file
# =============================================================================
def resolve_file(path_str: str) -> None:
    """Resolve a single file using mock client."""
    from dep_resolver.models import ResolverConfig
    from dep_resolver.resolver.resolver_stdlib import resolve_dependencies
    from dep_resolver.resolver.pypi_client_mock import PyPIClient as MockClient
    from dep_resolver.output.formatter import format_diff

    path = Path(path_str)
    if path.suffix == ".toml":
        from dep_resolver.parser.pyproject_toml import parse_pyproject_toml
        reqs, _ = parse_pyproject_toml(path)
    else:
        from dep_resolver.parser.requirements_txt import parse_requirements_txt
        reqs = parse_requirements_txt(path)

    print(f"Parsed {len(reqs)} requirements from {path.name}")
    config = ResolverConfig()
    result = resolve_dependencies(reqs, config, _client_class=MockClient)
    output = format_diff(reqs, result, color=True)
    print(output)


# =============================================================================
# Main
# =============================================================================
if __name__ == "__main__":
    args = sys.argv[1:]

    if "--resolve" in args:
        idx = args.index("--resolve")
        if idx + 1 < len(args):
            resolve_file(args[idx + 1])
        else:
            print("Error: --resolve requires a file path argument")
            sys.exit(1)
    elif "--tests" in args:
        passed, failed = run_tests()
        sys.exit(1 if failed > 0 else 0)
    else:
        print("dep-resolver demo runner")
        print("=" * 60)
        print("\nRunning tests...")
        passed, failed = run_tests()
        if failed == 0:
            print("\nRunning demos...")
            run_demos()
            print(f"\n{'='*60}")
            print("[OK] All demos completed successfully!")
        else:
            print(f"\nWARNING: {failed} tests failed. Fix tests before running demos.")
        sys.exit(1 if failed > 0 else 0)
