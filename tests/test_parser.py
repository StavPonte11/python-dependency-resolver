"""Tests for the requirements.txt and pyproject.toml parsers."""
from __future__ import annotations

from pathlib import Path

import pytest

from dep_resolver.parser.requirements_txt import parse_requirements_txt, _poetry_version_to_pep440
from dep_resolver.parser.pyproject_toml import parse_pyproject_toml, _poetry_version_to_pep440 as poetry_to_pep440

FIXTURES = Path(__file__).parent / "fixtures"


# ──────────────────────────────────────────────────────────────
# requirements.txt parser
# ──────────────────────────────────────────────────────────────

class TestRequirementsTxtParser:
    def test_basic_packages(self, tmp_path: Path) -> None:
        f = tmp_path / "req.txt"
        f.write_text("requests>=2.0\nflask==2.1.0\n")
        reqs = parse_requirements_txt(f)
        names = {r.name for r in reqs}
        assert "requests" in names
        assert "flask" in names

    def test_extras(self, tmp_path: Path) -> None:
        f = tmp_path / "req.txt"
        f.write_text("celery[redis,sqs]>=5.0\n")
        reqs = parse_requirements_txt(f)
        assert reqs[0].extras == ["redis", "sqs"]

    def test_markers(self, tmp_path: Path) -> None:
        f = tmp_path / "req.txt"
        f.write_text('pywin32>=300; sys_platform=="win32"\n')
        reqs = parse_requirements_txt(f)
        assert reqs[0].marker is not None
        assert "win32" in reqs[0].marker

    def test_inline_comment_stripped(self, tmp_path: Path) -> None:
        f = tmp_path / "req.txt"
        f.write_text("requests>=2.0  # the best HTTP library\n")
        reqs = parse_requirements_txt(f)
        assert reqs[0].name == "requests"
        assert "comment" not in str(reqs[0])

    def test_vcs_dep_passthrough(self, tmp_path: Path) -> None:
        f = tmp_path / "req.txt"
        f.write_text("git+https://github.com/psf/requests.git#egg=requests\n")
        reqs = parse_requirements_txt(f)
        assert reqs[0].is_vcs is True
        assert reqs[0].name == "requests"

    def test_recursive_include(self, tmp_path: Path) -> None:
        base = tmp_path / "base.txt"
        other = tmp_path / "other.txt"
        other.write_text("numpy>=1.21\n")
        base.write_text(f"-r {other.name}\nrequests>=2.0\n")
        reqs = parse_requirements_txt(base)
        names = {r.name for r in reqs}
        assert "numpy" in names
        assert "requests" in names

    def test_circular_include_guard(self, tmp_path: Path) -> None:
        a = tmp_path / "a.txt"
        b = tmp_path / "b.txt"
        a.write_text(f"-r b.txt\nrequests>=2.0\n")
        b.write_text(f"-r a.txt\nflask>=2.0\n")
        # Should not infinite loop
        reqs = parse_requirements_txt(a)
        assert len(reqs) >= 1

    def test_duplicate_merge(self, tmp_path: Path) -> None:
        f = tmp_path / "req.txt"
        f.write_text("requests>=2.0\nrequests>=2.5\n")
        reqs = parse_requirements_txt(f)
        assert len(reqs) == 1
        assert "2.0" in reqs[0].specifier
        assert "2.5" in reqs[0].specifier

    def test_name_normalization(self, tmp_path: Path) -> None:
        f = tmp_path / "req.txt"
        f.write_text("Pillow>=9.0\nPIL>=9.0\n")
        reqs = parse_requirements_txt(f)
        # Both normalized — Pillow normalizes to "pillow"
        names = {r.name for r in reqs}
        assert "pillow" in names

    def test_sample_fixture(self) -> None:
        reqs = parse_requirements_txt(FIXTURES / "sample_requirements.txt")
        names = {r.name for r in reqs}
        assert "requests" in names
        assert "flask" in names
        assert "celery" in names

    def test_invalid_requirement_raises(self, tmp_path: Path) -> None:
        f = tmp_path / "req.txt"
        f.write_text("not a valid >>> requirement\n")
        with pytest.raises(ValueError, match="Could not parse"):
            parse_requirements_txt(f)


# ──────────────────────────────────────────────────────────────
# pyproject.toml parser
# ──────────────────────────────────────────────────────────────

class TestPyprojectTomlParser:
    def test_pep621_basic(self) -> None:
        reqs, requires_python = parse_pyproject_toml(FIXTURES / "sample_pyproject.toml")
        names = {r.name for r in reqs}
        assert "requests" in names
        assert "flask" in names
        assert requires_python == ">=3.10"

    def test_pep621_no_optional_by_default(self) -> None:
        reqs, _ = parse_pyproject_toml(FIXTURES / "sample_pyproject.toml")
        names = {r.name for r in reqs}
        # dev optional group should not be included by default
        assert "pytest" not in names

    def test_pep621_include_optional_group(self) -> None:
        reqs, _ = parse_pyproject_toml(
            FIXTURES / "sample_pyproject.toml",
            include_groups=["dev"],
        )
        names = {r.name for r in reqs}
        assert "pytest" in names

    def test_missing_sections_raises(self, tmp_path: Path) -> None:
        f = tmp_path / "pyproject.toml"
        f.write_text('[build-system]\nrequires = ["setuptools"]\n')
        with pytest.raises(ValueError, match="no \\[project\\]"):
            parse_pyproject_toml(f)


# ──────────────────────────────────────────────────────────────
# Poetry version conversion
# ──────────────────────────────────────────────────────────────

class TestPoetryVersionConversion:
    @pytest.mark.parametrize("poetry,expected", [
        ("^1.2.3", ">=1.2.3,<2"),
        ("^0.2.3", ">=0.2.3,<0.3"),
        ("^0.0.3", ">=0.0.3,<0.0.4"),
        ("~1.2.3", ">=1.2.3,<1.3"),
        ("~1.2",   ">=1.2,<1.3"),
        (">=1.0,<2.0", ">=1.0,<2.0"),
        ("*",      ""),
        ("1.2.*",  ">=1.2.0,<1.3.0"),
        ("==1.2.3", "==1.2.3"),
    ])
    def test_conversion(self, poetry: str, expected: str) -> None:
        result = poetry_to_pep440(poetry)
        assert result == expected
