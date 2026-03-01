"""Basic parser tests for dep-resolver."""

from pathlib import Path
import pytest
from dep_resolver.parser.requirements_txt import parse_requirements_txt, _normalize_name
from dep_resolver.parser.pyproject_toml import parse_pyproject_toml

FIXTURES = Path(__file__).parent / "fixtures"


class TestBasicRequirementsParsing:
    def test_parse_sample_file(self):
        reqs = parse_requirements_txt(FIXTURES / "sample_requirements.txt")
        assert len(reqs) >= 5
        names = {r.name for r in reqs}
        assert "requests" in names
        assert "flask" in names

    def test_normalize_name(self):
        assert _normalize_name("PyYAML") == "pyyaml"
        assert _normalize_name("google_auth") == "google-auth"

    def test_empty_file(self):
        reqs = parse_requirements_txt(FIXTURES / "empty_requirements.txt")
        assert len(reqs) == 0


class TestBasicPyprojectParsing:
    def test_parse_sample_file(self):
        reqs, rp = parse_pyproject_toml(FIXTURES / "sample_pyproject.toml")
        assert len(reqs) >= 3
        assert rp is not None

    def test_parse_minimal(self):
        reqs, rp = parse_pyproject_toml(FIXTURES / "pyproject_pep621_minimal.toml")
        assert len(reqs) >= 1
        assert rp == ">=3.10"

    def test_poetry_basic(self):
        reqs, rp = parse_pyproject_toml(FIXTURES / "pyproject_poetry_basic.toml")
        assert len(reqs) >= 3
        names = {r.name for r in reqs}
        assert "python" not in names
