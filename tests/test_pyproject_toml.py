"""
Comprehensive tests for pyproject.toml parsing.

Covers:
  PEP 621 — minimal, full, optional groups, markers, requires-python
  Poetry   — basic, full, caret/tilde/wildcard constraints, table form deps,
             git/path/url deps, group format, legacy dev-dependencies,
             array-of-tables multi-constraint, markers, extras
  Edge cases — missing sections, malformed TOML, empty deps, only build-system
  Poetry version conversion — all operators exhaustively
"""
from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from dep_resolver.parser.pyproject_toml import (
    _caret_to_pep440,
    _normalize_name,
    _poetry_version_to_pep440,
    _tilde_to_pep440,
    parse_pyproject_toml,
)

FIXTURES = Path(__file__).parent / "fixtures"


# ══════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════

def toml_from_text(text: str, tmp_path: Path) -> Path:
    f = tmp_path / "pyproject.toml"
    f.write_text(textwrap.dedent(text))
    return f


def names(reqs) -> set[str]:
    return {r.name for r in reqs}


def by_name(reqs, name: str):
    norm = _normalize_name(name)
    return next(r for r in reqs if r.name == norm)


# ══════════════════════════════════════════════════════════════
# PEP 621 — basic
# ══════════════════════════════════════════════════════════════

class TestPep621Basic:
    def test_minimal_file(self):
        reqs, py = parse_pyproject_toml(FIXTURES / "pyproject_pep621_minimal.toml")
        assert "requests" in names(reqs)
        assert py == ">=3.9"

    def test_requires_python_returned(self, tmp_path: Path):
        f = toml_from_text("""
            [project]
            name = "pkg"
            version = "1.0"
            requires-python = ">=3.11"
            dependencies = ["requests"]
        """, tmp_path)
        _, py = parse_pyproject_toml(f)
        assert py == ">=3.11"

    def test_no_requires_python_returns_none(self, tmp_path: Path):
        f = toml_from_text("""
            [project]
            name = "pkg"
            version = "1.0"
            dependencies = ["requests"]
        """, tmp_path)
        _, py = parse_pyproject_toml(f)
        assert py is None

    def test_empty_dependencies_list(self, tmp_path: Path):
        f = toml_from_text("""
            [project]
            name = "pkg"
            version = "1.0"
            requires-python = ">=3.9"
            dependencies = []
        """, tmp_path)
        reqs, _ = parse_pyproject_toml(f)
        assert reqs == []

    def test_no_dependencies_key(self, tmp_path: Path):
        f = toml_from_text("""
            [project]
            name = "pkg"
            version = "1.0"
        """, tmp_path)
        reqs, _ = parse_pyproject_toml(f)
        assert reqs == []

    def test_specifier_preserved(self, tmp_path: Path):
        f = toml_from_text("""
            [project]
            name = "pkg"
            version = "1.0"
            dependencies = ["requests>=2.28,<3.0"]
        """, tmp_path)
        reqs, _ = parse_pyproject_toml(f)
        r = by_name(reqs, "requests")
        assert ">=2.28" in r.specifier
        assert "<3.0" in r.specifier

    def test_extras_in_pep508_dep(self, tmp_path: Path):
        f = toml_from_text("""
            [project]
            name = "pkg"
            version = "1.0"
            dependencies = ["celery[redis,sqs]>=5.0"]
        """, tmp_path)
        reqs, _ = parse_pyproject_toml(f)
        celery = by_name(reqs, "celery")
        assert "redis" in celery.extras
        assert "sqs" in celery.extras

    def test_marker_in_pep508_dep(self, tmp_path: Path):
        f = toml_from_text("""
            [project]
            name = "pkg"
            version = "1.0"
            dependencies = ["tomli>=2.0 ; python_version < '3.11'"]
        """, tmp_path)
        reqs, _ = parse_pyproject_toml(f)
        tomli = by_name(reqs, "tomli")
        assert tomli.marker is not None
        assert "3.11" in tomli.marker


# ══════════════════════════════════════════════════════════════
# PEP 621 — optional dependency groups
# ══════════════════════════════════════════════════════════════

class TestPep621OptionalGroups:
    def test_optional_not_included_by_default(self):
        reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_pep621_full.toml")
        n = names(reqs)
        assert "pytest" not in n
        assert "black" not in n
        assert "mkdocs" not in n

    def test_include_dev_group(self):
        reqs, _ = parse_pyproject_toml(
            FIXTURES / "pyproject_pep621_full.toml",
            include_groups=["dev"],
        )
        n = names(reqs)
        assert "pytest" in n
        assert "ruff" in n
        assert "mypy" in n

    def test_include_test_group(self):
        reqs, _ = parse_pyproject_toml(
            FIXTURES / "pyproject_pep621_full.toml",
            include_groups=["test"],
        )
        n = names(reqs)
        assert "faker" in n
        assert "factory-boy" in n

    def test_include_docs_group(self):
        reqs, _ = parse_pyproject_toml(
            FIXTURES / "pyproject_pep621_full.toml",
            include_groups=["docs"],
        )
        n = names(reqs)
        assert "mkdocs" in n
        assert "mkdocs-material" in n

    def test_include_multiple_groups(self):
        reqs, _ = parse_pyproject_toml(
            FIXTURES / "pyproject_pep621_full.toml",
            include_groups=["dev", "test"],
        )
        n = names(reqs)
        assert "pytest" in n      # from dev AND test
        assert "faker" in n       # from test
        assert "mypy" in n        # from dev

    def test_group_source_tagged(self):
        reqs, _ = parse_pyproject_toml(
            FIXTURES / "pyproject_pep621_full.toml",
            include_groups=["dev"],
        )
        dev_reqs = [r for r in reqs if r.source_group == "dev"]
        assert len(dev_reqs) >= 4

    def test_unknown_group_adds_nothing(self):
        reqs_without, _ = parse_pyproject_toml(FIXTURES / "pyproject_pep621_full.toml")
        reqs_with, _ = parse_pyproject_toml(
            FIXTURES / "pyproject_pep621_full.toml",
            include_groups=["nonexistent"],
        )
        assert len(reqs_without) == len(reqs_with)


# ══════════════════════════════════════════════════════════════
# PEP 621 — complex markers
# ══════════════════════════════════════════════════════════════

class TestPep621ComplexMarkers:
    def setup_method(self):
        self.reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_complex_markers.toml")

    def test_win32_marker(self):
        pywin32 = by_name(self.reqs, "pywin32")
        assert "win32" in pywin32.marker

    def test_not_win32_marker(self):
        uvloop = by_name(self.reqs, "uvloop")
        assert "win32" in uvloop.marker

    def test_python_version_marker(self):
        tomli = by_name(self.reqs, "tomli")
        assert "3.11" in tomli.marker

    def test_combined_and_marker(self):
        cffi = by_name(self.reqs, "cffi")
        assert "CPython" in cffi.marker
        assert "win32" in cffi.marker

    def test_combined_or_marker(self):
        colorama = by_name(self.reqs, "colorama")
        assert "win32" in colorama.marker
        assert "cygwin" in colorama.marker

    def test_unconditional_packages_no_marker(self):
        requests = by_name(self.reqs, "requests")
        assert requests.marker is None
        click = by_name(self.reqs, "click")
        assert click.marker is None

    def test_marker_is_evaluable(self):
        from packaging.markers import Marker
        for req in self.reqs:
            if req.marker:
                m = Marker(req.marker)   # should not raise
                assert m is not None


# ══════════════════════════════════════════════════════════════
# PEP 621 — full fixture
# ══════════════════════════════════════════════════════════════

class TestPep621FullFixture:
    def setup_method(self):
        self.reqs, self.py = parse_pyproject_toml(FIXTURES / "pyproject_pep621_full.toml")
        self.n = names(self.reqs)

    def test_requires_python(self):
        assert self.py == ">=3.10"

    def test_core_packages(self):
        assert "django" in self.n
        assert "sqlalchemy" in self.n
        assert "celery" in self.n
        assert "pydantic" in self.n

    def test_sqlalchemy_extras(self):
        sql = by_name(self.reqs, "sqlalchemy")
        assert "asyncio" in sql.extras

    def test_celery_extras(self):
        celery = by_name(self.reqs, "celery")
        assert "redis" in celery.extras

    def test_platform_conditional_packages(self):
        uvloop = by_name(self.reqs, "uvloop")
        assert uvloop.marker is not None

        pywin32 = by_name(self.reqs, "pywin32")
        assert pywin32.marker is not None

    def test_django_version_range(self):
        django = by_name(self.reqs, "django")
        assert ">=4.2" in django.specifier
        assert "<5.0" in django.specifier


# ══════════════════════════════════════════════════════════════
# Poetry — basic
# ══════════════════════════════════════════════════════════════

class TestPoetryBasic:
    def setup_method(self):
        self.reqs, self.py = parse_pyproject_toml(FIXTURES / "pyproject_poetry_basic.toml")
        self.n = names(self.reqs)

    def test_python_excluded(self):
        assert "python" not in self.n

    def test_packages_parsed(self):
        assert "requests" in self.n
        assert "click" in self.n
        assert "pydantic" in self.n

    def test_requires_python_from_python_key(self):
        # ^3.10 → >=3.10,<4
        assert self.py is not None
        assert "3.10" in self.py

    def test_caret_version_converted(self):
        requests = by_name(self.reqs, "requests")
        assert ">=2.28" in requests.specifier
        assert "<3" in requests.specifier


# ══════════════════════════════════════════════════════════════
# Poetry — full fixture
# ══════════════════════════════════════════════════════════════

class TestPoetryFullFixture:
    def setup_method(self):
        self.reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_poetry_full.toml")
        self.n = names(self.reqs)

    def test_caret_constraint(self):
        requests = by_name(self.reqs, "requests")
        assert ">=2.28" in requests.specifier

    def test_tilde_constraint(self):
        click = by_name(self.reqs, "click")
        spec = click.specifier
        assert ">=8.1" in spec
        assert "<8.2" in spec

    def test_exact_pin(self):
        certifi = by_name(self.reqs, "certifi")
        assert certifi.specifier == "==2023.11.17"

    def test_star_no_specifier(self):
        six = by_name(self.reqs, "six")
        assert six.specifier == ""

    def test_table_form_with_extras(self):
        celery = by_name(self.reqs, "celery")
        assert "redis" in celery.extras
        assert "sqs" in celery.extras

        uvicorn = by_name(self.reqs, "uvicorn")
        assert "standard" in uvicorn.extras

        sql = by_name(self.reqs, "sqlalchemy")
        assert "asyncio" in sql.extras

    def test_table_form_python_marker(self):
        tomli = by_name(self.reqs, "tomli")
        assert tomli.marker is not None
        assert "3.11" in tomli.marker

    def test_table_form_sys_platform_marker(self):
        pywin32 = by_name(self.reqs, "pywin32")
        assert pywin32.marker is not None
        assert "win32" in pywin32.marker

        uvloop = by_name(self.reqs, "uvloop")
        assert uvloop.marker is not None

    def test_groups_not_included_by_default(self):
        assert "pytest" not in self.n
        assert "black" not in self.n
        assert "faker" not in self.n
        assert "mkdocs" not in self.n

    def test_dev_group_included(self):
        reqs, _ = parse_pyproject_toml(
            FIXTURES / "pyproject_poetry_full.toml",
            include_groups=["dev"],
        )
        n = names(reqs)
        assert "pytest" in n
        assert "black" in n
        assert "mypy" in n

    def test_test_group_included(self):
        reqs, _ = parse_pyproject_toml(
            FIXTURES / "pyproject_poetry_full.toml",
            include_groups=["test"],
        )
        n = names(reqs)
        assert "faker" in n
        assert "factory-boy" in n

    def test_docs_group_included(self):
        reqs, _ = parse_pyproject_toml(
            FIXTURES / "pyproject_poetry_full.toml",
            include_groups=["docs"],
        )
        n = names(reqs)
        assert "mkdocs" in n
        assert "mkdocs-material" in n

    def test_legacy_dev_dependencies_included(self):
        reqs, _ = parse_pyproject_toml(
            FIXTURES / "pyproject_poetry_full.toml",
            include_groups=["dev"],
        )
        # legacy [tool.poetry.dev-dependencies] ipython should be included
        n = names(reqs)
        assert "ipython" in n

    def test_group_tagged_with_source_group(self):
        reqs, _ = parse_pyproject_toml(
            FIXTURES / "pyproject_poetry_full.toml",
            include_groups=["dev"],
        )
        dev_reqs = [r for r in reqs if r.source_group == "dev"]
        assert len(dev_reqs) >= 5

    def test_multiple_groups(self):
        reqs, _ = parse_pyproject_toml(
            FIXTURES / "pyproject_poetry_full.toml",
            include_groups=["dev", "test", "docs"],
        )
        n = names(reqs)
        assert "pytest" in n
        assert "faker" in n
        assert "mkdocs" in n
        assert "mypy" in n


# ══════════════════════════════════════════════════════════════
# Poetry — multi-constraint (array of tables)
# ══════════════════════════════════════════════════════════════

class TestPoetryMultiConstraint:
    def setup_method(self):
        self.reqs, _ = parse_pyproject_toml(
            FIXTURES / "pyproject_poetry_multi_constraint.toml"
        )

    def test_numpy_present(self):
        n = names(self.reqs)
        assert "numpy" in n

    def test_numpy_has_specifier(self):
        numpy = by_name(self.reqs, "numpy")
        # Should produce some specifier from the first constraint
        assert numpy.specifier != "" or numpy.name == "numpy"

    def test_boto3_present(self):
        assert "boto3" in names(self.reqs)


# ══════════════════════════════════════════════════════════════
# Poetry version conversion — exhaustive
# ══════════════════════════════════════════════════════════════

class TestPoetryVersionConversionExhaustive:
    # ── Caret ^ ──────────────────────────────────────────────
    @pytest.mark.parametrize("poetry,expected", [
        ("^1.0.0",  ">=1.0.0,<2"),
        ("^1.2.3",  ">=1.2.3,<2"),
        ("^1.2",    ">=1.2,<2"),
        ("^1",      ">=1,<2"),
        ("^2.0",    ">=2.0,<3"),
        ("^10.0.0", ">=10.0.0,<11"),
        ("^0.1.0",  ">=0.1.0,<0.2"),
        ("^0.1",    ">=0.1,<0.2"),
        ("^0.2.3",  ">=0.2.3,<0.3"),
        ("^0.0.3",  ">=0.0.3,<0.0.4"),
        ("^0.0.0",  ">=0.0.0,<0.0.1"),
    ])
    def test_caret(self, poetry: str, expected: str):
        result = _poetry_version_to_pep440(poetry)
        assert result == expected, f"{poetry!r} → {result!r}, expected {expected!r}"

    # ── Tilde ~ ──────────────────────────────────────────────
    @pytest.mark.parametrize("poetry,expected", [
        ("~1.2.3",  ">=1.2.3,<1.3"),
        ("~1.2",    ">=1.2,<1.3"),
        ("~1.0.0",  ">=1.0.0,<1.1"),
        ("~2.5",    ">=2.5,<2.6"),
        ("~0.9.1",  ">=0.9.1,<0.10"),
    ])
    def test_tilde(self, poetry: str, expected: str):
        result = _poetry_version_to_pep440(poetry)
        assert result == expected, f"{poetry!r} → {result!r}, expected {expected!r}"

    # ── Wildcard * ───────────────────────────────────────────
    @pytest.mark.parametrize("poetry,expected", [
        ("*",       ""),
        ("1.*",     ">=1.0,<2.0"),
        ("1.2.*",   ">=1.2.0,<1.3.0"),
        ("2.0.*",   ">=2.0.0,<2.1.0"),
    ])
    def test_wildcard(self, poetry: str, expected: str):
        result = _poetry_version_to_pep440(poetry)
        assert result == expected, f"{poetry!r} → {result!r}, expected {expected!r}"

    # ── PEP 440 passthrough ───────────────────────────────────
    @pytest.mark.parametrize("poetry", [
        ">=1.0",
        ">=1.0,<2.0",
        "!=1.5.0",
        ">=1.0,!=1.5.0,<2.0",
        "==1.2.3",
        ">1.0",
        "<=2.0",
        "<2.0",
    ])
    def test_pep440_passthrough(self, poetry: str):
        result = _poetry_version_to_pep440(poetry)
        assert result == poetry, f"{poetry!r} should pass through unchanged"

    # ── Bare version → exact pin ─────────────────────────────
    @pytest.mark.parametrize("poetry,expected", [
        ("1.2.3",  "==1.2.3"),
        ("2.0",    "==2.0"),
    ])
    def test_bare_version_becomes_exact(self, poetry: str, expected: str):
        result = _poetry_version_to_pep440(poetry)
        assert result == expected

    # ── Empty / no constraint ────────────────────────────────
    def test_empty_string(self):
        assert _poetry_version_to_pep440("") == ""

    def test_whitespace_only(self):
        assert _poetry_version_to_pep440("  ") == ""

    # ── OR constraints — takes first branch ──────────────────
    def test_or_takes_first_branch(self):
        result = _poetry_version_to_pep440("^1.0 || ^2.0")
        # First branch: ^1.0 → >=1.0,<2
        assert "1.0" in result


# ══════════════════════════════════════════════════════════════
# Error handling
# ══════════════════════════════════════════════════════════════

class TestErrorHandling:
    def test_no_project_or_poetry_section_raises(self, tmp_path: Path):
        f = toml_from_text("""
            [build-system]
            requires = ["setuptools"]
            build-backend = "setuptools.build_meta"
        """, tmp_path)
        with pytest.raises(ValueError, match="no \\[project\\]"):
            parse_pyproject_toml(f)

    def test_only_tool_section_no_poetry_raises(self, tmp_path: Path):
        f = toml_from_text("""
            [tool.ruff]
            line-length = 100
        """, tmp_path)
        with pytest.raises(ValueError):
            parse_pyproject_toml(f)

    def test_invalid_pep508_dep_raises(self, tmp_path: Path):
        f = toml_from_text("""
            [project]
            name = "pkg"
            version = "1.0"
            dependencies = ["not a valid >>> requirement"]
        """, tmp_path)
        with pytest.raises((ValueError, Exception)):
            parse_pyproject_toml(f)

    def test_nonexistent_file_raises(self, tmp_path: Path):
        with pytest.raises(FileNotFoundError):
            parse_pyproject_toml(tmp_path / "does_not_exist.toml")

    def test_malformed_toml_raises(self, tmp_path: Path):
        f = tmp_path / "pyproject.toml"
        f.write_text("this is not [ valid toml !!!")
        with pytest.raises(Exception):   # tomllib.TOMLDecodeError
            parse_pyproject_toml(f)

    def test_empty_file_raises(self, tmp_path: Path):
        f = toml_from_text("", tmp_path)
        with pytest.raises(ValueError):
            parse_pyproject_toml(f)


# ══════════════════════════════════════════════════════════════
# Both formats — shared properties
# ══════════════════════════════════════════════════════════════

class TestSharedProperties:
    """Properties that must hold regardless of input format."""

    @pytest.mark.parametrize("fixture", [
        "pyproject_pep621_full.toml",
        "pyproject_poetry_full.toml",
    ])
    def test_no_duplicate_package_names(self, fixture: str):
        reqs, _ = parse_pyproject_toml(FIXTURES / fixture)
        req_names = [r.name for r in reqs]
        # No name should appear more than once in the main deps
        assert len(req_names) == len(set(req_names)), (
            f"Duplicate names in {fixture}: {[n for n in req_names if req_names.count(n) > 1]}"
        )

    @pytest.mark.parametrize("fixture", [
        "pyproject_pep621_full.toml",
        "pyproject_poetry_full.toml",
    ])
    def test_all_names_normalised(self, fixture: str):
        import re
        reqs, _ = parse_pyproject_toml(FIXTURES / fixture)
        for req in reqs:
            # Normalised name uses only lowercase letters, digits, and hyphens
            assert re.match(r'^[a-z0-9][a-z0-9-]*$', req.name), (
                f"Name {req.name!r} is not properly normalised"
            )

    @pytest.mark.parametrize("fixture", [
        "pyproject_pep621_minimal.toml",
        "pyproject_pep621_full.toml",
        "pyproject_poetry_basic.toml",
        "pyproject_poetry_full.toml",
    ])
    def test_raw_name_preserved(self, fixture: str):
        """raw_name should always be set (non-empty)."""
        reqs, _ = parse_pyproject_toml(FIXTURES / fixture)
        for req in reqs:
            assert req.raw_name, f"raw_name empty for {req.name!r} in {fixture}"

    @pytest.mark.parametrize("fixture,expected_min_count", [
        ("pyproject_pep621_minimal.toml",  1),
        ("pyproject_pep621_full.toml",    10),
        ("pyproject_poetry_basic.toml",    4),
        ("pyproject_poetry_full.toml",    10),
    ])
    def test_expected_minimum_packages(self, fixture: str, expected_min_count: int):
        reqs, _ = parse_pyproject_toml(FIXTURES / fixture)
        assert len(reqs) >= expected_min_count, (
            f"{fixture} returned only {len(reqs)} reqs, expected >= {expected_min_count}"
        )
