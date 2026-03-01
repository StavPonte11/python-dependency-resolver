"""Comprehensive tests for pyproject.toml parser — 12 classes, ~86 test methods."""

from pathlib import Path
import re
import tempfile
import pytest

from dep_resolver.parser.pyproject_toml import parse_pyproject_toml, _poetry_version_to_pep440

FIXTURES = Path(__file__).parent / "fixtures"


# ============================================================
# TestPep621Basic
# ============================================================
class TestPep621Basic:
    def test_minimal_file(self):
        reqs, rp = parse_pyproject_toml(FIXTURES / "pyproject_pep621_minimal.toml")
        assert len(reqs) >= 1

    def test_requires_python_returned(self):
        _, rp = parse_pyproject_toml(FIXTURES / "pyproject_pep621_minimal.toml")
        assert rp == ">=3.10"

    def test_no_requires_python_returns_none(self):
        tmp = Path(tempfile.mktemp(suffix=".toml"))
        tmp.write_text('[project]\nname="x"\nversion="1"\ndependencies=["flask"]\n', encoding="utf-8")
        try:
            _, rp = parse_pyproject_toml(tmp)
            assert rp is None
        finally:
            tmp.unlink()

    def test_empty_dependencies_list(self):
        tmp = Path(tempfile.mktemp(suffix=".toml"))
        tmp.write_text('[project]\nname="x"\nversion="1"\ndependencies=[]\n', encoding="utf-8")
        try:
            reqs, _ = parse_pyproject_toml(tmp)
            assert len(reqs) == 0
        finally:
            tmp.unlink()

    def test_no_dependencies_key(self):
        tmp = Path(tempfile.mktemp(suffix=".toml"))
        tmp.write_text('[project]\nname="x"\nversion="1"\n', encoding="utf-8")
        try:
            reqs, _ = parse_pyproject_toml(tmp)
            assert len(reqs) == 0
        finally:
            tmp.unlink()

    def test_specifier_preserved(self):
        reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_pep621_minimal.toml")
        r = [x for x in reqs if x.name == "requests"][0]
        assert ">=2.28" in r.specifier

    def test_extras_in_dep(self):
        reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_pep621_full.toml")
        sa = [r for r in reqs if r.name == "sqlalchemy"][0]
        assert "asyncio" in sa.extras

    def test_marker_in_dep(self):
        reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_pep621_full.toml")
        tomli = [r for r in reqs if r.name == "tomli"]
        assert len(tomli) == 1
        assert tomli[0].marker is not None


# ============================================================
# TestPep621OptionalGroups
# ============================================================
class TestPep621OptionalGroups:
    def test_not_included_by_default(self):
        reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_pep621_full.toml")
        names = {r.name for r in reqs}
        assert "pytest" not in names

    def test_include_dev(self):
        reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_pep621_full.toml", include_groups=["dev"])
        names = {r.name for r in reqs}
        assert "pytest" in names

    def test_include_test(self):
        reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_pep621_full.toml", include_groups=["test"])
        names = {r.name for r in reqs}
        assert "pytest-cov" in names

    def test_include_docs(self):
        reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_pep621_full.toml", include_groups=["docs"])
        names = {r.name for r in reqs}
        assert "sphinx" in names

    def test_include_multiple(self):
        reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_pep621_full.toml", include_groups=["dev", "test"])
        names = {r.name for r in reqs}
        assert "pytest" in names
        assert "pytest-cov" in names

    def test_source_group_tagged(self):
        reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_pep621_full.toml", include_groups=["dev"])
        dev_reqs = [r for r in reqs if r.source_group == "dev"]
        assert len(dev_reqs) >= 1

    def test_unknown_group_adds_nothing(self):
        reqs_base, _ = parse_pyproject_toml(FIXTURES / "pyproject_pep621_full.toml")
        reqs_unk, _ = parse_pyproject_toml(FIXTURES / "pyproject_pep621_full.toml", include_groups=["nonexistent"])
        assert len(reqs_unk) == len(reqs_base)


# ============================================================
# TestPep621ComplexMarkers
# ============================================================
class TestPep621ComplexMarkers:
    @pytest.fixture(autouse=True)
    def setup(self):
        self.reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_complex_markers.toml")
        self.by_name = {r.name: r for r in self.reqs}

    def test_win32(self):
        assert self.by_name["pywin32"].marker is not None
        assert "win32" in self.by_name["pywin32"].marker

    def test_not_win32(self):
        assert self.by_name["uvloop"].marker is not None

    def test_python_version(self):
        assert self.by_name["tomli"].marker is not None
        assert "python_version" in self.by_name["tomli"].marker

    def test_and_combo(self):
        assert self.by_name["cffi"].marker is not None
        assert "and" in self.by_name["cffi"].marker

    def test_or_combo(self):
        assert self.by_name["pyreadline3"].marker is not None
        assert "or" in self.by_name["pyreadline3"].marker

    def test_unconditional_no_marker(self):
        assert self.by_name["click"].marker is None
        assert self.by_name["requests"].marker is None

    def test_all_markers_evaluable(self):
        from packaging.markers import Marker
        for r in self.reqs:
            if r.marker:
                Marker(r.marker)  # Should not raise


# ============================================================
# TestPep621FullFixture
# ============================================================
class TestPep621FullFixture:
    @pytest.fixture(autouse=True)
    def setup(self):
        self.reqs, self.rp = parse_pyproject_toml(FIXTURES / "pyproject_pep621_full.toml")
        self.by_name = {r.name: r for r in self.reqs}

    def test_requires_python(self):
        assert self.rp == ">=3.10"

    def test_core_packages(self):
        expected = {"flask", "requests", "click", "sqlalchemy", "celery", "django"}
        assert expected.issubset(set(self.by_name.keys()))

    def test_sqlalchemy_extras(self):
        assert "asyncio" in self.by_name["sqlalchemy"].extras

    def test_celery_extras(self):
        assert "redis" in self.by_name["celery"].extras
        assert "sqs" in self.by_name["celery"].extras

    def test_platform_conditional(self):
        assert "pywin32" in self.by_name
        assert "uvloop" in self.by_name

    def test_django_version_range(self):
        assert ">=" in self.by_name["django"].specifier
        assert "<" in self.by_name["django"].specifier


# ============================================================
# TestPoetryBasic
# ============================================================
class TestPoetryBasic:
    @pytest.fixture(autouse=True)
    def setup(self):
        self.reqs, self.rp = parse_pyproject_toml(FIXTURES / "pyproject_poetry_basic.toml")
        self.names = {r.name for r in self.reqs}

    def test_python_key_excluded(self):
        assert "python" not in self.names

    def test_packages_parsed(self):
        assert "requests" in self.names
        assert "flask" in self.names
        assert "click" in self.names

    def test_requires_python_from_python_key(self):
        assert self.rp is not None
        assert ">=" in self.rp

    def test_caret_converted(self):
        r = [x for x in self.reqs if x.name == "requests"][0]
        assert ">=" in r.specifier and "<" in r.specifier


# ============================================================
# TestPoetryFullFixture
# ============================================================
class TestPoetryFullFixture:
    @pytest.fixture(autouse=True)
    def setup(self):
        self.reqs_base, _ = parse_pyproject_toml(FIXTURES / "pyproject_poetry_full.toml")
        self.by_name_base = {r.name: r for r in self.reqs_base}

    def test_caret_constraint(self):
        f = self.by_name_base["flask"]
        assert ">=" in f.specifier and "<" in f.specifier

    def test_tilde_constraint(self):
        c = self.by_name_base["click"]
        assert ">=" in c.specifier and "<" in c.specifier

    def test_exact_pin(self):
        assert self.by_name_base["certifi"].specifier == "==2024.6.2"

    def test_star_no_specifier(self):
        assert self.by_name_base["six"].specifier == ""

    def test_table_form_extras(self):
        c = self.by_name_base["celery"]
        assert "redis" in c.extras
        assert "sqs" in c.extras

    def test_table_form_python_marker(self):
        t = self.by_name_base["tomli"]
        assert t.marker is not None
        assert "3.11" in t.marker

    def test_table_form_platform_marker(self):
        assert self.by_name_base["pywin32"].marker is not None
        assert self.by_name_base["uvloop"].marker is not None

    def test_groups_not_included_by_default(self):
        names = set(self.by_name_base.keys())
        assert "pytest" not in names

    def test_dev_group(self):
        reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_poetry_full.toml", include_groups=["dev"])
        names = {r.name for r in reqs}
        assert "pytest" in names

    def test_test_group(self):
        reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_poetry_full.toml", include_groups=["test"])
        names = {r.name for r in reqs}
        assert "pytest-cov" in names

    def test_docs_group(self):
        reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_poetry_full.toml", include_groups=["docs"])
        names = {r.name for r in reqs}
        assert "sphinx" in names

    def test_legacy_dev_dependencies(self):
        reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_poetry_full.toml", include_groups=["dev"])
        names = {r.name for r in reqs}
        assert "ipython" in names

    def test_source_group_tagged(self):
        reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_poetry_full.toml", include_groups=["dev"])
        dev_reqs = [r for r in reqs if r.source_group == "dev"]
        assert len(dev_reqs) >= 1


# ============================================================
# TestPoetryMultiConstraint
# ============================================================
class TestPoetryMultiConstraint:
    @pytest.fixture(autouse=True)
    def setup(self):
        self.reqs, _ = parse_pyproject_toml(FIXTURES / "pyproject_poetry_multi_constraint.toml")
        self.by_name = {r.name: r for r in self.reqs}

    def test_numpy_present(self):
        assert "numpy" in self.by_name

    def test_numpy_has_specifier(self):
        assert self.by_name["numpy"].specifier != ""

    def test_boto3_present(self):
        assert "boto3" in self.by_name


# ============================================================
# TestPoetryVersionConversionExhaustive
# ============================================================
class TestPoetryVersionConversionExhaustive:
    @pytest.mark.parametrize("inp,expected", [
        ("^1.2.3", ">=1.2.3,<2"),
        ("^1.0", ">=1.0,<2"),
        ("^1.0.0", ">=1.0.0,<2"),
        ("^0.2.3", ">=0.2.3,<0.3"),
        ("^0.0.3", ">=0.0.3,<0.0.4"),
        ("^0.0", ">=0.0,<1"),
        ("^2.0.0", ">=2.0.0,<3"),
        ("^0.1.0", ">=0.1.0,<0.2"),
        ("^0.1", ">=0.1,<0.2"),
        ("^10.2.3", ">=10.2.3,<11"),
        ("^1.2", ">=1.2,<2"),
    ])
    def test_caret(self, inp, expected):
        assert _poetry_version_to_pep440(inp) == expected

    @pytest.mark.parametrize("inp,expected", [
        ("~1.2.3", ">=1.2.3,<1.3"),
        ("~1.2", ">=1.2,<1.3"),
        ("~0.2.3", ">=0.2.3,<0.3"),
        ("~2.0", ">=2.0,<2.1"),
        ("~0.0.3", ">=0.0.3,<0.1"),
    ])
    def test_tilde(self, inp, expected):
        assert _poetry_version_to_pep440(inp) == expected

    @pytest.mark.parametrize("inp,expected", [
        ("*", ""),
        ("1.2.*", ">=1.2.0,<1.3.0"),
        ("1.*", ">=1.0,<2.0"),
        ("0.*", ">=0.0,<1.0"),
    ])
    def test_wildcard(self, inp, expected):
        assert _poetry_version_to_pep440(inp) == expected

    @pytest.mark.parametrize("inp,expected", [
        (">=1.0,<2.0", ">=1.0,<2.0"),
        ("==1.2.3", "==1.2.3"),
        ("!=1.0", "!=1.0"),
        (">=3.10", ">=3.10"),
        ("<4.0", "<4.0"),
        (">1.0", ">1.0"),
        ("~=2.7", "~=2.7"),
        ("<=3.0", "<=3.0"),
    ])
    def test_passthrough(self, inp, expected):
        assert _poetry_version_to_pep440(inp) == expected

    @pytest.mark.parametrize("inp,expected", [
        ("1.2.3", "==1.2.3"),
        ("0.9", "==0.9"),
    ])
    def test_bare_version(self, inp, expected):
        assert _poetry_version_to_pep440(inp) == expected

    def test_empty_string(self):
        assert _poetry_version_to_pep440("") == ""

    def test_whitespace(self):
        assert _poetry_version_to_pep440("   ") == ""

    def test_or_constraint(self):
        result = _poetry_version_to_pep440("^1.0 || ^2.0")
        assert ">=" in result  # Uses first branch


# ============================================================
# TestErrorHandling
# ============================================================
class TestErrorHandling:
    def test_no_project_or_poetry(self):
        tmp = Path(tempfile.mktemp(suffix=".toml"))
        tmp.write_text('[build-system]\nrequires=["setuptools"]\n', encoding="utf-8")
        try:
            with pytest.raises(ValueError):
                parse_pyproject_toml(tmp)
        finally:
            tmp.unlink()

    def test_only_tool_no_poetry(self):
        tmp = Path(tempfile.mktemp(suffix=".toml"))
        tmp.write_text('[tool.black]\nline-length=88\n', encoding="utf-8")
        try:
            with pytest.raises(ValueError):
                parse_pyproject_toml(tmp)
        finally:
            tmp.unlink()

    def test_nonexistent_file(self):
        with pytest.raises(FileNotFoundError):
            parse_pyproject_toml(Path("/nonexistent/file.toml"))

    def test_malformed_toml(self):
        tmp = Path(tempfile.mktemp(suffix=".toml"))
        tmp.write_text("this is not valid toml [[[", encoding="utf-8")
        try:
            with pytest.raises(ValueError):
                parse_pyproject_toml(tmp)
        finally:
            tmp.unlink()

    def test_empty_file(self):
        tmp = Path(tempfile.mktemp(suffix=".toml"))
        tmp.write_text("", encoding="utf-8")
        try:
            with pytest.raises(ValueError):
                parse_pyproject_toml(tmp)
        finally:
            tmp.unlink()


# ============================================================
# TestSharedProperties
# ============================================================
class TestSharedProperties:
    @pytest.mark.parametrize("fixture", [
        "pyproject_pep621_full.toml",
        "pyproject_poetry_full.toml",
    ])
    def test_no_duplicate_names(self, fixture):
        reqs, _ = parse_pyproject_toml(FIXTURES / fixture)
        names = [r.name for r in reqs]
        assert len(names) == len(set(names)), f"Duplicates found: {[n for n in names if names.count(n) > 1]}"

    @pytest.mark.parametrize("fixture", [
        "pyproject_pep621_full.toml",
        "pyproject_poetry_full.toml",
    ])
    def test_all_names_normalized(self, fixture):
        reqs, _ = parse_pyproject_toml(FIXTURES / fixture)
        for r in reqs:
            assert r.name == r.name.lower(), f"{r.name} is not lowercase"
            assert "_" not in r.name, f"{r.name} contains underscore"

    @pytest.mark.parametrize("fixture", [
        "pyproject_pep621_minimal.toml",
        "pyproject_pep621_full.toml",
        "pyproject_poetry_basic.toml",
        "pyproject_poetry_full.toml",
    ])
    def test_raw_name_always_set(self, fixture):
        reqs, _ = parse_pyproject_toml(FIXTURES / fixture)
        for r in reqs:
            assert r.raw_name is not None and r.raw_name != ""

    @pytest.mark.parametrize("fixture,min_count", [
        ("pyproject_pep621_minimal.toml", 1),
        ("pyproject_pep621_full.toml", 10),
        ("pyproject_poetry_basic.toml", 3),
        ("pyproject_poetry_full.toml", 8),
    ])
    def test_expected_minimum_count(self, fixture, min_count):
        reqs, _ = parse_pyproject_toml(FIXTURES / fixture)
        assert len(reqs) >= min_count
