"""Comprehensive tests for requirements.txt parser — 12 classes, ~110 test methods."""

from pathlib import Path
import tempfile
import pytest
from packaging.markers import Marker

from dep_resolver.parser.requirements_txt import (
    parse_requirements_txt,
    _normalize_name,
    _strip_comment,
)

FIXTURES = Path(__file__).parent / "fixtures"


# ============================================================
# TestNameNormalisation
# ============================================================
class TestNameNormalisation:
    @pytest.mark.parametrize("raw,expected", [
        ("PyYAML", "pyyaml"),
        ("google_auth", "google-auth"),
        ("A--B__C..D", "a-b-c-d"),
        ("Flask", "flask"),
        ("django", "django"),
        ("SQLAlchemy", "sqlalchemy"),
        ("Py_YAML", "py-yaml"),
        ("google_cloud_storage", "google-cloud-storage"),
        ("UPPER_CASE___PKG", "upper-case-pkg"),
        ("simple", "simple"),
    ])
    def test_normalize(self, raw, expected):
        assert _normalize_name(raw) == expected


# ============================================================
# TestSpecifierOperators
# ============================================================
class TestSpecifierOperators:
    def _parse_line(self, line):
        tmp = Path(tempfile.mktemp(suffix=".txt"))
        tmp.write_text(line + "\n", encoding="utf-8")
        try:
            return parse_requirements_txt(tmp)
        finally:
            tmp.unlink()

    def test_exact_pin(self):
        reqs = self._parse_line("certifi==2024.6.2")
        assert reqs[0].specifier == "==2024.6.2"

    def test_not_equal(self):
        reqs = self._parse_line("urllib3!=2.0.0")
        assert "!=2.0.0" in reqs[0].specifier

    def test_less_than(self):
        reqs = self._parse_line("werkzeug<4.0")
        assert reqs[0].specifier == "<4.0"

    def test_less_equal(self):
        reqs = self._parse_line("jinja2<=3.2.0")
        assert reqs[0].specifier == "<=3.2.0"

    def test_greater_than(self):
        reqs = self._parse_line("click>8.0")
        assert reqs[0].specifier == ">8.0"

    def test_greater_equal(self):
        reqs = self._parse_line("flask>=2.0")
        assert reqs[0].specifier == ">=2.0"

    def test_compatible_patch(self):
        reqs = self._parse_line("pydantic~=2.7.0")
        assert reqs[0].specifier == "~=2.7.0"

    def test_compatible_minor(self):
        reqs = self._parse_line("Django~=4.2")
        assert reqs[0].specifier == "~=4.2"

    def test_compound_two_part(self):
        reqs = self._parse_line("numpy>=1.24,<2.0")
        assert ">=" in reqs[0].specifier and "<" in reqs[0].specifier

    def test_compound_with_exclusions(self):
        reqs = self._parse_line("requests>=2.28,!=2.29.0,!=2.30.0")
        assert "!=" in reqs[0].specifier

    def test_no_specifier(self):
        reqs = self._parse_line("redis")
        assert reqs[0].specifier == ""

    def test_post_release(self):
        reqs = self._parse_line("setuptools>=70.0.0.post1")
        assert "post" in reqs[0].specifier

    def test_prerelease_pin(self):
        reqs = self._parse_line("pytest==8.2.2rc1")
        assert "rc1" in reqs[0].specifier

    def test_fixture_file(self):
        reqs = parse_requirements_txt(FIXTURES / "specifier_types_requirements.txt")
        assert len(reqs) >= 10


# ============================================================
# TestExtras
# ============================================================
class TestExtras:
    def _parse_line(self, line):
        tmp = Path(tempfile.mktemp(suffix=".txt"))
        tmp.write_text(line + "\n", encoding="utf-8")
        try:
            return parse_requirements_txt(tmp)
        finally:
            tmp.unlink()

    def test_single_extra(self):
        reqs = self._parse_line("httpx[http2]>=0.25")
        assert reqs[0].extras == ["http2"]

    def test_multiple_extras_sorted(self):
        reqs = self._parse_line("celery[sqs,redis]>=5.3")
        assert reqs[0].extras == ["redis", "sqs"]

    def test_extras_with_spaces(self):
        reqs = self._parse_line("celery[ redis , sqs ]>=5.3")
        assert "redis" in reqs[0].extras
        assert "sqs" in reqs[0].extras

    def test_four_extras(self):
        reqs = self._parse_line("celery[redis,sqs,memcache,eventlet]>=5.3")
        assert len(reqs[0].extras) == 4

    def test_extras_preserved_in_specifier_string(self):
        reqs = self._parse_line("SQLAlchemy[asyncio]>=2.0")
        assert reqs[0].name == "sqlalchemy"
        assert reqs[0].extras == ["asyncio"]

    def test_case_handling(self):
        reqs = self._parse_line("SQLAlchemy[ASYNCIO]>=2.0")
        assert "asyncio" in [e.lower() for e in reqs[0].extras]


# ============================================================
# TestMarkers
# ============================================================
class TestMarkers:
    def _parse_line(self, line):
        tmp = Path(tempfile.mktemp(suffix=".txt"))
        tmp.write_text(line + "\n", encoding="utf-8")
        try:
            return parse_requirements_txt(tmp)
        finally:
            tmp.unlink()

    def test_sys_platform_win32(self):
        reqs = self._parse_line('pywin32>=306; sys_platform == "win32"')
        assert reqs[0].marker is not None
        assert "win32" in reqs[0].marker

    def test_python_version_lt(self):
        reqs = self._parse_line('tomli>=2.0; python_version < "3.11"')
        assert "python_version" in reqs[0].marker

    def test_python_version_gte(self):
        reqs = self._parse_line('numpy>=1.26; python_version >= "3.12"')
        assert reqs[0].marker is not None

    def test_combined_and(self):
        reqs = self._parse_line('cffi>=1.12; platform_python_implementation == "CPython" and sys_platform != "win32"')
        assert "and" in reqs[0].marker

    def test_combined_or(self):
        reqs = self._parse_line('pyreadline3>=3.4; sys_platform == "win32" or sys_platform == "cygwin"')
        assert "or" in reqs[0].marker

    def test_implementation(self):
        reqs = self._parse_line('greenlet>=3.0; platform_python_implementation == "CPython"')
        assert "CPython" in reqs[0].marker

    def test_no_marker(self):
        reqs = self._parse_line("click>=8.0")
        assert reqs[0].marker is None

    def test_marker_is_evaluable(self):
        reqs = self._parse_line('tomli>=2.0; python_version < "3.11"')
        m = Marker(reqs[0].marker)
        # Should not raise
        m.evaluate()


# ============================================================
# TestComments
# ============================================================
class TestComments:
    def _parse_line(self, line):
        tmp = Path(tempfile.mktemp(suffix=".txt"))
        tmp.write_text(line + "\n", encoding="utf-8")
        try:
            return parse_requirements_txt(tmp)
        finally:
            tmp.unlink()

    def test_full_line_comment(self):
        reqs = self._parse_line("# this is a comment")
        assert len(reqs) == 0

    def test_inline_comment(self):
        reqs = self._parse_line("flask>=2.0  # web framework")
        assert len(reqs) == 1
        assert reqs[0].name == "flask"

    def test_hash_in_vcs_url_not_stripped(self):
        reqs = self._parse_line("git+https://github.com/org/repo.git#egg=mylib")
        assert len(reqs) == 1
        assert reqs[0].name == "mylib"

    def test_hash_in_marker_not_stripped(self):
        reqs = self._parse_line('tomli>=2.0; python_version < "3.11"  # needed for old python')
        assert len(reqs) == 1
        assert reqs[0].name == "tomli"

    def test_empty_lines(self):
        reqs = self._parse_line("")
        assert len(reqs) == 0

    def test_indented_comments(self):
        reqs = self._parse_line("    # indented comment")
        assert len(reqs) == 0

    @pytest.mark.parametrize("line,expected", [
        ("flask>=2.0 # comment", "flask>=2.0"),
        ("# full comment", ""),
        ("no_comment", "no_comment"),
        ('marker ; python_version < "3.11"  # inline', 'marker ; python_version < "3.11"'),
        ("  spaces  # trailing", "spaces"),
    ])
    def test_strip_comment(self, line, expected):
        result = _strip_comment(line)
        assert result.strip() == expected.strip()


# ============================================================
# TestContinuationLines
# ============================================================
class TestContinuationLines:
    def _parse_text(self, text):
        tmp = Path(tempfile.mktemp(suffix=".txt"))
        tmp.write_text(text, encoding="utf-8")
        try:
            return parse_requirements_txt(tmp)
        finally:
            tmp.unlink()

    def test_two_line_continuation(self):
        reqs = self._parse_text("requests[security,socks]>=2.28,\\\n    <3.0\n")
        assert len(reqs) == 1
        assert reqs[0].name == "requests"
        assert "<3.0" in reqs[0].specifier or "<3.0" in reqs[0].specifier

    def test_three_line_continuation(self):
        reqs = self._parse_text("urllib3>=1.21.1,\\\n    !=2.0.0,\\\n    <3.0\n")
        assert len(reqs) == 1
        assert "!=2.0.0" in reqs[0].specifier


# ============================================================
# TestVcsAndUrlDeps
# ============================================================
class TestVcsAndUrlDeps:
    def _parse_line(self, line):
        tmp = Path(tempfile.mktemp(suffix=".txt"))
        tmp.write_text(line + "\n", encoding="utf-8")
        try:
            return parse_requirements_txt(tmp)
        finally:
            tmp.unlink()

    def test_git_https(self):
        reqs = self._parse_line("git+https://github.com/org/repo.git#egg=mylib")
        assert reqs[0].is_vcs is True
        assert reqs[0].name == "mylib"

    def test_git_ssh(self):
        reqs = self._parse_line("git+ssh://git@github.com/org/repo.git#egg=mylib")
        assert reqs[0].is_vcs is True

    def test_git_with_branch(self):
        reqs = self._parse_line("git+https://github.com/org/repo.git@master#egg=mylib")
        assert reqs[0].is_vcs is True
        assert reqs[0].name == "mylib"

    def test_hg_passthrough(self):
        reqs = self._parse_line("hg+https://example.com/repo#egg=hgpkg")
        assert reqs[0].is_vcs is True
        assert reqs[0].name == "hgpkg"

    def test_url_dep(self):
        reqs = self._parse_line("https://example.com/pkg-1.0.tar.gz")
        assert reqs[0].is_url is True

    def test_editable_git(self):
        reqs = self._parse_line("-e git+https://github.com/org/repo.git#egg=mylib")
        assert reqs[0].is_editable is True
        assert reqs[0].is_vcs is True
        assert reqs[0].name == "mylib"

    def test_mixed_vcs_and_normal(self):
        text = "flask>=3.0\ngit+https://github.com/org/repo.git#egg=mylib\nclick>=8.0\n"
        tmp = Path(tempfile.mktemp(suffix=".txt"))
        tmp.write_text(text, encoding="utf-8")
        try:
            reqs = parse_requirements_txt(tmp)
        finally:
            tmp.unlink()
        assert len(reqs) == 3
        vcs = [r for r in reqs if r.is_vcs]
        assert len(vcs) == 1

    def test_vcs_without_egg(self):
        reqs = self._parse_line("git+https://github.com/org/my-repo.git")
        assert reqs[0].is_vcs is True
        assert reqs[0].name == "my-repo"


# ============================================================
# TestRecursiveIncludes
# ============================================================
class TestRecursiveIncludes:
    def _parse_text(self, text, base_dir=None):
        tmp = Path(tempfile.mktemp(suffix=".txt", dir=base_dir))
        tmp.write_text(text, encoding="utf-8")
        try:
            return parse_requirements_txt(tmp)
        finally:
            tmp.unlink()

    def test_single_level(self):
        with tempfile.TemporaryDirectory() as td:
            sub = Path(td) / "sub.txt"
            sub.write_text("click>=8.0\n", encoding="utf-8")
            main = Path(td) / "main.txt"
            main.write_text(f"-r sub.txt\nflask>=3.0\n", encoding="utf-8")
            reqs = parse_requirements_txt(main)
            names = {r.name for r in reqs}
            assert "click" in names
            assert "flask" in names

    def test_long_form(self):
        with tempfile.TemporaryDirectory() as td:
            sub = Path(td) / "sub.txt"
            sub.write_text("click>=8.0\n", encoding="utf-8")
            main = Path(td) / "main.txt"
            main.write_text(f"--requirement sub.txt\n", encoding="utf-8")
            reqs = parse_requirements_txt(main)
            assert len(reqs) >= 1

    def test_three_level_deep_fixture(self):
        reqs = parse_requirements_txt(FIXTURES / "nested_includes" / "main.txt")
        names = {r.name for r in reqs}
        assert len(reqs) >= 12
        assert "flask" in names
        assert "click" in names
        assert "sqlalchemy" in names
        assert "packaging" in names

    def test_circular_include_guard(self):
        with tempfile.TemporaryDirectory() as td:
            a = Path(td) / "a.txt"
            b = Path(td) / "b.txt"
            a.write_text("-r b.txt\nflask>=3.0\n", encoding="utf-8")
            b.write_text("-r a.txt\nclick>=8.0\n", encoding="utf-8")
            reqs = parse_requirements_txt(a)
            # Should not infinite loop
            assert len(reqs) >= 1

    def test_self_include_guard(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "self.txt"
            f.write_text("-r self.txt\nflask>=3.0\n", encoding="utf-8")
            reqs = parse_requirements_txt(f)
            assert len(reqs) >= 1

    def test_constraint_file(self):
        with tempfile.TemporaryDirectory() as td:
            c = Path(td) / "constraints.txt"
            c.write_text("flask<4.0\n", encoding="utf-8")
            main = Path(td) / "main.txt"
            main.write_text("-c constraints.txt\nflask>=2.0\n", encoding="utf-8")
            reqs = parse_requirements_txt(main)
            flask_reqs = [r for r in reqs if r.name == "flask"]
            assert len(flask_reqs) == 1
            assert "<4.0" in flask_reqs[0].specifier


# ============================================================
# TestDuplicateMerging
# ============================================================
class TestDuplicateMerging:
    def _parse_text(self, text):
        tmp = Path(tempfile.mktemp(suffix=".txt"))
        tmp.write_text(text, encoding="utf-8")
        try:
            return parse_requirements_txt(tmp)
        finally:
            tmp.unlink()

    def test_simple_duplicate(self):
        reqs = self._parse_text("requests>=2.28\nrequests<3.0\n")
        assert len(reqs) == 1
        assert ">=2.28" in reqs[0].specifier
        assert "<3.0" in reqs[0].specifier

    def test_duplicate_with_exclusion(self):
        reqs = self._parse_text("django>=4.2\ndjango!=4.2.1\n")
        assert len(reqs) == 1
        assert "!=4.2.1" in reqs[0].specifier

    def test_case_insensitive_merging(self):
        reqs = self._parse_text("Django>=4.2\ndjango<5.0\nDJANGO!=4.2.1\n")
        django_reqs = [r for r in reqs if r.name == "django"]
        assert len(django_reqs) == 1

    def test_extras_merged(self):
        reqs = self._parse_text("celery[redis]>=5.3\ncelery[sqs]>=5.3\n")
        celery = [r for r in reqs if r.name == "celery"][0]
        assert "redis" in celery.extras
        assert "sqs" in celery.extras

    def test_exact_duplicate_idempotent(self):
        reqs = self._parse_text("click==8.1.7\nclick==8.1.7\n")
        assert len(reqs) == 1

    def test_fixture_file(self):
        reqs = parse_requirements_txt(FIXTURES / "duplicates_requirements.txt")
        names = [r.name for r in reqs]
        assert names.count("django") == 1
        assert names.count("celery") == 1
        assert names.count("click") == 1


# ============================================================
# TestEmptyFiles
# ============================================================
class TestEmptyFiles:
    def test_fully_empty(self):
        tmp = Path(tempfile.mktemp(suffix=".txt"))
        tmp.write_text("", encoding="utf-8")
        try:
            reqs = parse_requirements_txt(tmp)
        finally:
            tmp.unlink()
        assert len(reqs) == 0

    def test_comments_only_fixture(self):
        reqs = parse_requirements_txt(FIXTURES / "empty_requirements.txt")
        assert len(reqs) == 0

    def test_whitespace_only(self):
        tmp = Path(tempfile.mktemp(suffix=".txt"))
        tmp.write_text("   \n  \n\n   \n", encoding="utf-8")
        try:
            reqs = parse_requirements_txt(tmp)
        finally:
            tmp.unlink()
        assert len(reqs) == 0

    def test_single_package(self):
        tmp = Path(tempfile.mktemp(suffix=".txt"))
        tmp.write_text("flask\n", encoding="utf-8")
        try:
            reqs = parse_requirements_txt(tmp)
        finally:
            tmp.unlink()
        assert len(reqs) == 1


# ============================================================
# TestIgnoredOptions
# ============================================================
class TestIgnoredOptions:
    def _parse_text(self, text):
        tmp = Path(tempfile.mktemp(suffix=".txt"))
        tmp.write_text(text, encoding="utf-8")
        try:
            return parse_requirements_txt(tmp)
        finally:
            tmp.unlink()

    def test_index_url(self):
        reqs = self._parse_text("--index-url https://pypi.org/simple\nflask>=3.0\n")
        assert len(reqs) == 1

    def test_extra_index_url(self):
        reqs = self._parse_text("--extra-index-url https://custom.pypi.org/simple\nclick>=8.0\n")
        assert len(reqs) == 1

    def test_no_binary(self):
        reqs = self._parse_text("--no-binary :all:\nflask>=3.0\n")
        assert len(reqs) == 1

    def test_trusted_host(self):
        reqs = self._parse_text("--trusted-host pypi.org\nflask>=3.0\n")
        assert len(reqs) == 1


# ============================================================
# TestComplexRealWorldFixture
# ============================================================
class TestComplexRealWorldFixture:
    @pytest.fixture(autouse=True)
    def setup(self):
        self.reqs = parse_requirements_txt(FIXTURES / "complex_requirements.txt")
        self.names = {r.name for r in self.reqs}
        self.by_name = {r.name: r for r in self.reqs}

    def test_core_packages_present(self):
        expected = {"django", "djangorestframework", "whitenoise", "psycopg2",
                    "sqlalchemy", "alembic", "celery", "kombu", "redis",
                    "requests", "httpx", "aiohttp", "numpy", "pandas",
                    "scikit-learn", "scipy"}
        assert expected.issubset(self.names)

    def test_extras_parsed_correctly(self):
        assert "asyncio" in self.by_name["sqlalchemy"].extras
        assert "redis" in self.by_name["celery"].extras
        assert "sqs" in self.by_name["celery"].extras
        assert "http2" in self.by_name["httpx"].extras
        assert "django" in self.by_name["sentry-sdk"].extras

    def test_platform_markers_present(self):
        assert self.by_name["pywin32"].marker is not None
        assert "win32" in self.by_name["pywin32"].marker
        assert self.by_name["uvloop"].marker is not None

    def test_python_version_markers(self):
        assert self.by_name["tomli"].marker is not None
        assert "python_version" in self.by_name["tomli"].marker

    def test_compound_specifiers(self):
        assert ">=" in self.by_name["numpy"].specifier
        assert "<" in self.by_name["numpy"].specifier
        assert ">=" in self.by_name["django"].specifier
        assert "<" in self.by_name["django"].specifier

    def test_vcs_dep_is_passthrough(self):
        starlette = self.by_name["starlette"]
        assert starlette.is_vcs is True

    def test_total_count(self):
        non_vcs = [r for r in self.reqs if not r.is_vcs]
        assert len(non_vcs) >= 25


# ============================================================
# TestEdgeCasesFixture
# ============================================================
class TestEdgeCasesFixture:
    @pytest.fixture(autouse=True)
    def setup(self):
        self.reqs = parse_requirements_txt(FIXTURES / "edge_cases_requirements.txt")
        self.by_name = {r.name: r for r in self.reqs}

    def test_continuation_line_parsed(self):
        assert "requests" in self.by_name
        req = self.by_name["requests"]
        assert "security" in req.extras or "socks" in req.extras

    def test_compatible_release(self):
        assert "flask" in self.by_name
        assert "~=" in self.by_name["flask"].specifier

    def test_multiple_exclusions(self):
        # urllib3 has multiple != exclusions
        assert "urllib3" in self.by_name
        assert "!=" in self.by_name["urllib3"].specifier

    def test_url_dep_present(self):
        url_deps = [r for r in self.reqs if r.is_url]
        assert len(url_deps) >= 1

    def test_editable_install(self):
        my_tool = self.by_name.get("my-tool")
        assert my_tool is not None
        assert my_tool.is_editable is True
        assert my_tool.is_vcs is True

    def test_normalized_names(self):
        assert "py-yaml" in self.by_name
        assert "google-cloud-storage" in self.by_name

    def test_exact_pin(self):
        assert self.by_name["certifi"].specifier == "==2024.6.2"

    def test_combined_and_marker(self):
        assert "cffi" in self.by_name
        assert "and" in self.by_name["cffi"].marker
