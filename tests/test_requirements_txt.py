"""
Comprehensive tests for requirements.txt parsing.

Covers: basic specs, all operator types, extras, markers, name normalization,
        inline comments, continuation lines, VCS/URL deps, editable installs,
        -r recursive includes (multi-level), circular include guard,
        -c constraint files, duplicate merging, empty files,
        and complex real-world fixtures.
"""
from __future__ import annotations

import textwrap
from pathlib import Path

import pytest
from packaging.requirements import Requirement

from dep_resolver.parser.requirements_txt import (
    _normalize_name,
    _strip_comment,
    parse_requirements_txt,
)

FIXTURES = Path(__file__).parent / "fixtures"


# ══════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════

def req_from_text(text: str, tmp_path: Path):
    """Write *text* to a temp file and parse it."""
    f = tmp_path / "req.txt"
    f.write_text(textwrap.dedent(text))
    return parse_requirements_txt(f)


def names(reqs) -> set[str]:
    return {r.name for r in reqs}


def by_name(reqs, name: str):
    return next(r for r in reqs if r.name == _normalize_name(name))


# ══════════════════════════════════════════════════════════════
# Name normalisation
# ══════════════════════════════════════════════════════════════

class TestNameNormalisation:
    @pytest.mark.parametrize("raw,expected", [
        ("Requests",         "requests"),
        ("FLASK",            "flask"),
        ("Pillow",           "pillow"),
        ("PyYAML",           "pyyaml"),
        ("Py_YAML",          "py-yaml"),
        ("google-auth",      "google-auth"),
        ("google_auth",      "google-auth"),
        ("google.auth",      "google-auth"),
        ("My.Package_Name",  "my-package-name"),
        ("A--B__C..D",       "a-b-c-d"),
    ])
    def test_normalization(self, raw: str, expected: str):
        assert _normalize_name(raw) == expected

    def test_normalised_in_parsed_requirement(self, tmp_path: Path):
        reqs = req_from_text("PyYAML>=6.0\n", tmp_path)
        assert reqs[0].name == "pyyaml"
        assert reqs[0].raw_name == "PyYAML"   # raw_name preserved


# ══════════════════════════════════════════════════════════════
# Version specifier operators
# ══════════════════════════════════════════════════════════════

class TestSpecifierOperators:
    def test_equal(self, tmp_path: Path):
        reqs = req_from_text("pkg==1.2.3\n", tmp_path)
        assert reqs[0].specifier == "==1.2.3"

    def test_not_equal(self, tmp_path: Path):
        reqs = req_from_text("pkg!=1.2.3\n", tmp_path)
        assert "!=1.2.3" in reqs[0].specifier

    def test_less_than(self, tmp_path: Path):
        reqs = req_from_text("pkg<2.0\n", tmp_path)
        assert "<2.0" in reqs[0].specifier

    def test_less_equal(self, tmp_path: Path):
        reqs = req_from_text("pkg<=2.0\n", tmp_path)
        assert "<=2.0" in reqs[0].specifier

    def test_greater_than(self, tmp_path: Path):
        reqs = req_from_text("pkg>1.0\n", tmp_path)
        assert ">1.0" in reqs[0].specifier

    def test_greater_equal(self, tmp_path: Path):
        reqs = req_from_text("pkg>=1.0\n", tmp_path)
        assert ">=1.0" in reqs[0].specifier

    def test_compatible_release_patch(self, tmp_path: Path):
        reqs = req_from_text("Flask~=2.3.0\n", tmp_path)
        assert "~=2.3.0" in reqs[0].specifier

    def test_compatible_release_minor(self, tmp_path: Path):
        reqs = req_from_text("Werkzeug~=3.0\n", tmp_path)
        assert "~=3.0" in reqs[0].specifier

    def test_compound_specifier(self, tmp_path: Path):
        reqs = req_from_text("pkg>=1.0,<2.0\n", tmp_path)
        spec = reqs[0].specifier
        assert ">=1.0" in spec and "<2.0" in spec

    def test_compound_with_exclusion(self, tmp_path: Path):
        reqs = req_from_text("urllib3>=1.26,!=2.0.0,!=2.0.1,<3\n", tmp_path)
        spec = reqs[0].specifier
        assert ">=1.26" in spec
        assert "!=2.0.0" in spec
        assert "!=2.0.1" in spec
        assert "<3" in spec

    def test_no_specifier_means_any(self, tmp_path: Path):
        reqs = req_from_text("six\n", tmp_path)
        assert reqs[0].specifier == ""

    def test_post_release(self, tmp_path: Path):
        reqs = req_from_text("pkg==1.0.post1\n", tmp_path)
        assert "post1" in reqs[0].specifier

    def test_pre_release_pin(self, tmp_path: Path):
        reqs = req_from_text("pkg==1.0a1\n", tmp_path)
        assert "1.0a1" in reqs[0].specifier

    def test_all_operators_fixture(self):
        reqs = parse_requirements_txt(FIXTURES / "specifier_types_requirements.txt")
        names_set = names(reqs)
        assert "pkg-eq" in names_set
        assert "pkg-range" in names_set
        assert "pkg-complex" in names_set


# ══════════════════════════════════════════════════════════════
# Extras
# ══════════════════════════════════════════════════════════════

class TestExtras:
    def test_single_extra(self, tmp_path: Path):
        reqs = req_from_text("celery[redis]>=5.0\n", tmp_path)
        assert reqs[0].extras == ["redis"]

    def test_multiple_extras_sorted(self, tmp_path: Path):
        reqs = req_from_text("celery[sqs,redis,auth]>=5.0\n", tmp_path)
        # Extras sorted alphabetically
        assert reqs[0].extras == sorted(["sqs", "redis", "auth"])

    def test_extras_with_spaces(self, tmp_path: Path):
        reqs = req_from_text("uvicorn[ standard ]>=0.24\n", tmp_path)
        assert "standard" in reqs[0].extras

    def test_extras_preserved_in_specifier_str(self, tmp_path: Path):
        reqs = req_from_text("boto3[crt]>=1.28\n", tmp_path)
        r = reqs[0]
        assert r.name == "boto3"
        assert "crt" in r.extras
        assert ">=1.28" in r.specifier

    def test_four_extras(self, tmp_path: Path):
        reqs = req_from_text("paramiko[invoke,ed25519,gss,transport]>=3.3\n", tmp_path)
        assert len(reqs[0].extras) == 4

    def test_extras_case_preserved(self, tmp_path: Path):
        # Extras are lowercase by convention but we preserve as-written
        reqs = req_from_text("pkg[MyExtra]>=1.0\n", tmp_path)
        assert "MyExtra" in reqs[0].extras or "myextra" in reqs[0].extras


# ══════════════════════════════════════════════════════════════
# Environment markers
# ══════════════════════════════════════════════════════════════

class TestMarkers:
    def test_sys_platform_win32(self, tmp_path: Path):
        reqs = req_from_text('pywin32>=306 ; sys_platform == "win32"\n', tmp_path)
        assert reqs[0].marker is not None
        assert "win32" in reqs[0].marker

    def test_python_version_lt(self, tmp_path: Path):
        reqs = req_from_text('tomli>=2.0 ; python_version < "3.11"\n', tmp_path)
        assert "3.11" in reqs[0].marker

    def test_python_version_gte(self, tmp_path: Path):
        reqs = req_from_text('importlib-resources>=6.0 ; python_version >= "3.9"\n', tmp_path)
        assert reqs[0].marker is not None

    def test_combined_and_marker(self, tmp_path: Path):
        reqs = req_from_text(
            'cffi>=1.15 ; platform_python_implementation == "CPython" and sys_platform != "win32"\n',
            tmp_path,
        )
        m = reqs[0].marker
        assert "CPython" in m
        assert "win32" in m

    def test_combined_or_marker(self, tmp_path: Path):
        reqs = req_from_text(
            'colorama>=0.4 ; sys_platform == "win32" or sys_platform == "cygwin"\n',
            tmp_path,
        )
        m = reqs[0].marker
        assert "win32" in m
        assert "cygwin" in m

    def test_implementation_marker(self, tmp_path: Path):
        reqs = req_from_text(
            'greenlet>=3.0 ; platform_python_implementation == "CPython"\n',
            tmp_path,
        )
        assert "CPython" in reqs[0].marker

    def test_no_marker(self, tmp_path: Path):
        reqs = req_from_text("requests>=2.28\n", tmp_path)
        assert reqs[0].marker is None

    def test_marker_is_valid_pep508(self, tmp_path: Path):
        """Parsed marker should be evaluable by packaging.markers.Marker."""
        from packaging.markers import Marker
        reqs = req_from_text('pkg>=1.0 ; python_version >= "3.9"\n', tmp_path)
        m = Marker(reqs[0].marker)
        assert m.evaluate({"python_version": "3.11"}) is True
        assert m.evaluate({"python_version": "3.8"}) is False


# ══════════════════════════════════════════════════════════════
# Comments
# ══════════════════════════════════════════════════════════════

class TestComments:
    def test_full_line_comment_ignored(self, tmp_path: Path):
        reqs = req_from_text("# just a comment\nrequests>=2.0\n", tmp_path)
        assert len(reqs) == 1

    def test_inline_comment_stripped(self, tmp_path: Path):
        reqs = req_from_text("requests>=2.0  # best HTTP lib\n", tmp_path)
        assert reqs[0].specifier == ">=2.0"

    def test_hash_in_url_not_treated_as_comment(self, tmp_path: Path):
        reqs = req_from_text(
            "git+https://github.com/org/pkg.git#egg=pkg\n", tmp_path
        )
        assert reqs[0].is_vcs is True
        assert reqs[0].name == "pkg"

    def test_hash_in_marker_not_stripped(self, tmp_path: Path):
        # Marker with a hash inside a string should survive
        reqs = req_from_text(
            'pkg>=1.0 ; sys_platform != "win32"  # linux only\n', tmp_path
        )
        assert "win32" in reqs[0].marker
        assert "#" not in reqs[0].marker

    def test_empty_lines_ignored(self, tmp_path: Path):
        reqs = req_from_text("\n\n  \n\nrequests>=2.0\n\n", tmp_path)
        assert len(reqs) == 1

    def test_indented_comment_ignored(self, tmp_path: Path):
        reqs = req_from_text("   # indented comment\nrequests>=2.0\n", tmp_path)
        assert len(reqs) == 1

    @pytest.mark.parametrize("line,expected", [
        ("requests>=2.0 # comment", "requests>=2.0"),
        ("pkg==1.0  # pin because reasons", "pkg==1.0"),
        ("# full line", ""),
        ("no-comment>=1.0", "no-comment>=1.0"),
        ('pkg>=1.0 ; python_version < "3.11"  # backport', 'pkg>=1.0 ; python_version < "3.11"'),
    ])
    def test_strip_comment_unit(self, line: str, expected: str):
        assert _strip_comment(line).strip() == expected.strip()


# ══════════════════════════════════════════════════════════════
# Continuation lines
# ══════════════════════════════════════════════════════════════

class TestContinuationLines:
    def test_two_line_continuation(self, tmp_path: Path):
        reqs = req_from_text(
            "requests[security] \\\n    >=2.28.0\n",
            tmp_path,
        )
        assert reqs[0].name == "requests"
        assert "security" in reqs[0].extras
        assert ">=2.28.0" in reqs[0].specifier

    def test_three_line_continuation(self, tmp_path: Path):
        reqs = req_from_text(
            "requests[security,socks] \\\n    >=2.28.0, \\\n    !=2.29.0\n",
            tmp_path,
        )
        r = reqs[0]
        assert "security" in r.extras
        assert "socks" in r.extras
        assert ">=2.28.0" in r.specifier
        assert "!=2.29.0" in r.specifier


# ══════════════════════════════════════════════════════════════
# VCS and URL dependencies
# ══════════════════════════════════════════════════════════════

class TestVcsAndUrlDeps:
    def test_git_https(self, tmp_path: Path):
        reqs = req_from_text(
            "git+https://github.com/psf/requests.git#egg=requests\n", tmp_path
        )
        assert reqs[0].is_vcs is True
        assert reqs[0].name == "requests"

    def test_git_ssh(self, tmp_path: Path):
        reqs = req_from_text(
            "git+ssh://git@github.com/org/private.git#egg=private-pkg\n", tmp_path
        )
        assert reqs[0].is_vcs is True

    def test_git_with_branch(self, tmp_path: Path):
        reqs = req_from_text(
            "git+https://github.com/encode/starlette.git@master#egg=starlette-dev\n",
            tmp_path,
        )
        assert reqs[0].is_vcs is True
        assert reqs[0].name == "starlette-dev"

    def test_hg_passthrough(self, tmp_path: Path):
        reqs = req_from_text(
            "hg+https://bitbucket.org/org/pkg#egg=pkg\n", tmp_path
        )
        assert reqs[0].is_vcs is True

    def test_url_dep(self, tmp_path: Path):
        reqs = req_from_text(
            "https://example.com/packages/mypkg-1.0.tar.gz\n", tmp_path
        )
        assert reqs[0].is_url is True

    def test_editable_git(self, tmp_path: Path):
        reqs = req_from_text(
            "-e git+https://github.com/org/mylib.git#egg=mylib\n", tmp_path
        )
        assert reqs[0].is_editable is True
        assert reqs[0].is_vcs is True

    def test_vcs_and_normal_mixed(self, tmp_path: Path):
        reqs = req_from_text(
            "requests>=2.28\ngit+https://github.com/org/pkg.git#egg=pkg\n",
            tmp_path,
        )
        normal = [r for r in reqs if not r.is_vcs]
        vcs = [r for r in reqs if r.is_vcs]
        assert len(normal) == 1
        assert len(vcs) == 1

    def test_vcs_without_egg_fragment(self, tmp_path: Path):
        # No #egg= — name derived from repo
        reqs = req_from_text(
            "git+https://github.com/org/my-cool-lib.git\n", tmp_path
        )
        assert reqs[0].is_vcs is True
        # name extracted from repo slug
        assert reqs[0].name  # just check it's non-empty


# ══════════════════════════════════════════════════════════════
# -r recursive includes
# ══════════════════════════════════════════════════════════════

class TestRecursiveIncludes:
    def test_single_level_include(self, tmp_path: Path):
        other = tmp_path / "other.txt"
        other.write_text("numpy>=1.24\n")
        base = tmp_path / "base.txt"
        base.write_text(f"-r other.txt\nrequests>=2.28\n")
        reqs = parse_requirements_txt(base)
        n = names(reqs)
        assert "numpy" in n
        assert "requests" in n

    def test_double_dash_requirement_flag(self, tmp_path: Path):
        other = tmp_path / "other.txt"
        other.write_text("numpy>=1.24\n")
        base = tmp_path / "base.txt"
        base.write_text(f"--requirement other.txt\nrequests>=2.28\n")
        reqs = parse_requirements_txt(base)
        assert "numpy" in names(reqs)

    def test_three_level_deep_include(self):
        """Real 3-level fixture: main → base/core → shared/utils."""
        main = FIXTURES / "nested_includes" / "main.txt"
        reqs = parse_requirements_txt(main)
        n = names(reqs)
        # Level 1: main.txt own packages
        assert "django" in n
        assert "gunicorn" in n
        # Level 2: base/core.txt
        assert "requests" in n
        assert "httpx" in n
        assert "pydantic" in n
        # Level 2: base/db.txt
        assert "sqlalchemy" in n
        assert "alembic" in n
        # Level 3: shared/utils.txt
        assert "click" in n
        assert "rich" in n
        assert "python-dotenv" in n

    def test_circular_include_does_not_loop(self, tmp_path: Path):
        a = tmp_path / "a.txt"
        b = tmp_path / "b.txt"
        a.write_text("-r b.txt\npkg-a>=1.0\n")
        b.write_text("-r a.txt\npkg-b>=1.0\n")
        reqs = parse_requirements_txt(a)
        n = names(reqs)
        assert "pkg-a" in n
        assert "pkg-b" in n

    def test_self_include_guard(self, tmp_path: Path):
        f = tmp_path / "self.txt"
        f.write_text("-r self.txt\nrequests>=2.0\n")
        reqs = parse_requirements_txt(f)
        assert "requests" in names(reqs)

    def test_include_with_absolute_path(self, tmp_path: Path):
        other = tmp_path / "other.txt"
        other.write_text("numpy>=1.24\n")
        base = tmp_path / "base.txt"
        base.write_text(f"-r {other}\nrequests>=2.0\n")
        reqs = parse_requirements_txt(base)
        assert "numpy" in names(reqs)

    def test_constraint_file_included(self, tmp_path: Path):
        constraints = tmp_path / "constraints.txt"
        constraints.write_text("requests>=2.28\n")
        base = tmp_path / "base.txt"
        base.write_text(f"-c constraints.txt\nrequests\n")
        reqs = parse_requirements_txt(base)
        # requests appears at least once
        req_names = [r.name for r in reqs]
        assert "requests" in req_names


# ══════════════════════════════════════════════════════════════
# Duplicate merging
# ══════════════════════════════════════════════════════════════

class TestDuplicateMerging:
    def test_simple_duplicate_merged(self, tmp_path: Path):
        reqs = req_from_text("requests>=2.0\nrequests>=2.28\n", tmp_path)
        assert len(reqs) == 1
        assert ">=2.0" in reqs[0].specifier
        assert ">=2.28" in reqs[0].specifier

    def test_duplicate_with_exclusion_merged(self, tmp_path: Path):
        reqs = req_from_text(
            "requests>=2.0\nrequests!=2.30.0\nrequests>=2.28\n", tmp_path
        )
        assert len(reqs) == 1
        spec = reqs[0].specifier
        assert ">=2.0" in spec
        assert ">=2.28" in spec
        assert "!=2.30.0" in spec

    def test_case_insensitive_name_merging(self, tmp_path: Path):
        reqs = req_from_text("Django>=4.0\ndjango<5.0\nDJANGO!=4.1.0\n", tmp_path)
        assert len(reqs) == 1
        spec = reqs[0].specifier
        assert ">=4.0" in spec
        assert "<5.0" in spec
        assert "!=4.1.0" in spec

    def test_extras_merged_across_duplicates(self, tmp_path: Path):
        reqs = req_from_text("celery[redis]>=5.0\ncelery[sqs]>=5.2\n", tmp_path)
        assert len(reqs) == 1
        assert "redis" in reqs[0].extras
        assert "sqs" in reqs[0].extras

    def test_exact_duplicate_pin_idempotent(self, tmp_path: Path):
        reqs = req_from_text("click==8.1.7\nclick==8.1.7\n", tmp_path)
        assert len(reqs) == 1
        assert "==8.1.7" in reqs[0].specifier

    def test_duplicate_fixtures_file(self):
        reqs = parse_requirements_txt(FIXTURES / "duplicates_requirements.txt")
        n = names(reqs)
        # Despite multiple entries, each package appears once
        req_name_list = [r.name for r in reqs]
        assert req_name_list.count("requests") == 1
        assert req_name_list.count("django") == 1
        assert req_name_list.count("celery") == 1
        assert req_name_list.count("click") == 1


# ══════════════════════════════════════════════════════════════
# Empty and near-empty files
# ══════════════════════════════════════════════════════════════

class TestEmptyFiles:
    def test_fully_empty_file(self, tmp_path: Path):
        f = tmp_path / "empty.txt"
        f.write_text("")
        reqs = parse_requirements_txt(f)
        assert reqs == []

    def test_comments_only_file(self):
        reqs = parse_requirements_txt(FIXTURES / "empty_requirements.txt")
        assert reqs == []

    def test_whitespace_only_file(self, tmp_path: Path):
        f = tmp_path / "ws.txt"
        f.write_text("   \n\n   \n")
        reqs = parse_requirements_txt(f)
        assert reqs == []

    def test_single_package(self, tmp_path: Path):
        f = tmp_path / "single.txt"
        f.write_text("requests>=2.28\n")
        reqs = parse_requirements_txt(f)
        assert len(reqs) == 1


# ══════════════════════════════════════════════════════════════
# Options / flags that should be ignored
# ══════════════════════════════════════════════════════════════

class TestIgnoredOptions:
    def test_index_url_ignored(self, tmp_path: Path):
        reqs = req_from_text(
            "--index-url https://pypi.org/simple\nrequests>=2.28\n", tmp_path
        )
        assert names(reqs) == {"requests"}

    def test_extra_index_url_ignored(self, tmp_path: Path):
        reqs = req_from_text(
            "--extra-index-url https://my.artifactory.com/simple\nflask>=3.0\n",
            tmp_path,
        )
        assert names(reqs) == {"flask"}

    def test_no_binary_ignored(self, tmp_path: Path):
        reqs = req_from_text("--no-binary :all:\nnumpy>=1.24\n", tmp_path)
        assert names(reqs) == {"numpy"}

    def test_trusted_host_ignored(self, tmp_path: Path):
        reqs = req_from_text("--trusted-host my.host.com\nrequests>=2.0\n", tmp_path)
        assert names(reqs) == {"requests"}


# ══════════════════════════════════════════════════════════════
# Complex real-world fixture
# ══════════════════════════════════════════════════════════════

class TestComplexRealWorldFixture:
    def setup_method(self):
        self.reqs = parse_requirements_txt(FIXTURES / "complex_requirements.txt")
        self.names = names(self.reqs)

    def test_all_core_packages_present(self):
        expected = {
            "django", "djangorestframework", "psycopg2-binary",
            "sqlalchemy", "celery", "redis", "requests", "httpx", "numpy",
            "pandas", "scikit-learn", "cryptography", "pyjwt", "pydantic",
            "sentry-sdk", "click", "rich",
        }
        for pkg in expected:
            assert pkg in self.names, f"{pkg!r} missing from parsed requirements"

    def test_extras_parsed_correctly(self):
        sqlalchemy = by_name(self.reqs, "sqlalchemy")
        assert "asyncio" in sqlalchemy.extras

        celery = by_name(self.reqs, "celery")
        assert "redis" in celery.extras
        assert "sqs" in celery.extras

        httpx = by_name(self.reqs, "httpx")
        assert "http2" in httpx.extras

        sentry = by_name(self.reqs, "sentry-sdk")
        assert "django" in sentry.extras

    def test_platform_markers_present(self):
        pywin32 = by_name(self.reqs, "pywin32")
        assert pywin32.marker is not None
        assert "win32" in pywin32.marker

        uvloop = by_name(self.reqs, "uvloop")
        assert uvloop.marker is not None
        assert "win32" in uvloop.marker

    def test_python_version_markers_present(self):
        tomli = by_name(self.reqs, "tomli")
        assert tomli.marker is not None
        assert "3.11" in tomli.marker

    def test_compound_version_specifiers(self):
        numpy = by_name(self.reqs, "numpy")
        assert ">=1.24" in numpy.specifier
        assert "<2.0" in numpy.specifier

        django = by_name(self.reqs, "django")
        assert ">=4.2" in django.specifier
        assert "<5.0" in django.specifier

    def test_vcs_dep_is_passthrough(self):
        vcs_reqs = [r for r in self.reqs if r.is_vcs]
        assert len(vcs_reqs) >= 1
        assert any("starlette" in r.name for r in vcs_reqs)

    def test_total_package_count(self):
        # 25+ real packages (excluding VCS)
        normal = [r for r in self.reqs if not r.is_vcs and not r.is_url]
        assert len(normal) >= 25


# ══════════════════════════════════════════════════════════════
# Edge-case fixture
# ══════════════════════════════════════════════════════════════

class TestEdgeCasesFixture:
    def setup_method(self):
        self.reqs = parse_requirements_txt(FIXTURES / "edge_cases_requirements.txt")
        self.names_set = names(self.reqs)

    def test_continuation_lines_parsed(self):
        requests = by_name(self.reqs, "requests")
        assert "security" in requests.extras
        assert "socks" in requests.extras
        assert ">=2.28.0" in requests.specifier
        assert "!=2.29.0" in requests.specifier

    def test_compatible_release_flask(self):
        flask = by_name(self.reqs, "flask")
        assert "~=2.3.0" in flask.specifier

    def test_multiple_exclusions_urllib3(self):
        urllib3 = by_name(self.reqs, "urllib3")
        assert "!=2.0.0" in urllib3.specifier
        assert "!=2.0.1" in urllib3.specifier
        assert "!=2.0.2" in urllib3.specifier

    def test_url_dep_present(self):
        url_reqs = [r for r in self.reqs if r.is_url]
        assert len(url_reqs) >= 1

    def test_editable_vcs_is_editable(self):
        editable = [r for r in self.reqs if r.is_editable]
        assert len(editable) >= 1

    def test_normalised_names(self):
        # Py_YAML → py-yaml
        assert "py-yaml" in self.names_set
        # google_cloud_storage → google-cloud-storage
        assert "google-cloud-storage" in self.names_set

    def test_certifi_exact_pin(self):
        certifi = by_name(self.reqs, "certifi")
        assert certifi.specifier == "==2023.11.17"

    def test_combined_marker(self):
        cffi = by_name(self.reqs, "cffi")
        assert cffi.marker is not None
        assert "CPython" in cffi.marker
        assert "win32" in cffi.marker
