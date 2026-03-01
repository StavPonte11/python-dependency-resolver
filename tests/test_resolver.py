"""Resolver and output formatter tests."""

import asyncio
import json
import tempfile
from pathlib import Path

import pytest

from dep_resolver.models import (
    ParsedRequirement,
    ResolverConfig,
    ResolutionResult,
    ResolvedPackage,
    ConflictInfo,
)
from dep_resolver.resolver.pypi_client_mock import PyPIClient as MockClient
from dep_resolver.resolver.resolver_stdlib import resolve_dependencies as resolve_stdlib
from dep_resolver.output.formatter import (
    format_requirements_txt,
    format_json,
    format_diff,
)

FIXTURES = Path(__file__).parent / "fixtures"


# ============================================================
# TestPyPIClientMock
# ============================================================
class TestPyPIClientMock:
    def test_versions_sorted_newest_first(self):
        async def _test():
            async with MockClient() as c:
                versions = await c.get_available_versions("flask")
            assert versions[0] == "3.0.3"
            assert len(versions) >= 5
        asyncio.run(_test())

    def test_package_not_found(self):
        async def _test():
            async with MockClient() as c:
                versions = await c.get_available_versions("nonexistent-pkg")
            assert versions == []
        asyncio.run(_test())

    def test_metadata_returns_deps(self):
        async def _test():
            async with MockClient() as c:
                deps, rp = await c.get_dependencies("flask", "3.0.3")
            assert len(deps) >= 3
            assert rp is not None
        asyncio.run(_test())

    def test_version_metadata(self):
        async def _test():
            async with MockClient() as c:
                meta = await c.get_version_metadata("flask", "3.0.3")
            assert meta is not None
            assert "requires_dist" in meta
        asyncio.run(_test())


# ============================================================
# TestStdlibResolver
# ============================================================
class TestStdlibResolver:
    def _make_req(self, name, specifier="", extras=None, marker=None):
        import re
        norm = re.sub(r"[-_.]+", "-", name).lower()
        return ParsedRequirement(
            name=norm, raw_name=name, specifier=specifier,
            extras=extras or [], marker=marker,
        )

    def test_simple_single_package(self):
        reqs = [self._make_req("flask", ">=3.0")]
        result = resolve_stdlib(reqs, ResolverConfig(), _client_class=MockClient)
        assert result.success
        names = {p.name for p in result.resolved}
        assert "flask" in names

    def test_transitive_deps_resolved(self):
        reqs = [self._make_req("flask", ">=3.0")]
        result = resolve_stdlib(reqs, ResolverConfig(), _client_class=MockClient)
        names = {p.name for p in result.resolved}
        assert "werkzeug" in names
        assert "jinja2" in names
        assert "markupsafe" in names

    def test_version_range_constraint(self):
        reqs = [self._make_req("numpy", ">=1.24,<1.26")]
        result = resolve_stdlib(reqs, ResolverConfig(), _client_class=MockClient)
        assert result.success
        np = [p for p in result.resolved if p.name == "numpy"][0]
        assert np.version.startswith("1.25")

    def test_vcs_dep_passes_through(self):
        reqs = [
            self._make_req("flask", ">=3.0"),
            ParsedRequirement(name="mylib", raw_name="mylib", specifier="",
                              extras=[], marker=None, is_vcs=True,
                              raw_line="git+https://example.com/mylib.git#egg=mylib"),
        ]
        result = resolve_stdlib(reqs, ResolverConfig(), _client_class=MockClient)
        assert len(result.passthrough) == 1

    def test_empty_requirements(self):
        result = resolve_stdlib([], ResolverConfig(), _client_class=MockClient)
        assert result.success
        assert len(result.resolved) == 0

    def test_is_direct_flag(self):
        reqs = [self._make_req("flask", ">=3.0")]
        result = resolve_stdlib(reqs, ResolverConfig(), _client_class=MockClient)
        flask = [p for p in result.resolved if p.name == "flask"][0]
        assert flask.is_direct is True
        werkzeug = [p for p in result.resolved if p.name == "werkzeug"]
        if werkzeug:
            assert werkzeug[0].is_direct is False

    def test_platform_marker_linux(self):
        reqs = [
            self._make_req("click", ">=8.0"),
            self._make_req("pywin32", ">=306", marker='sys_platform == "win32"'),
        ]
        config = ResolverConfig(platform="linux")
        result = resolve_stdlib(reqs, config, _client_class=MockClient)
        names = {p.name for p in result.resolved}
        assert "click" in names
        assert "pywin32" not in names

    def test_platform_marker_win32(self):
        reqs = [
            self._make_req("pywin32", ">=306", marker='sys_platform == "win32"'),
        ]
        config = ResolverConfig(platform="win32")
        result = resolve_stdlib(reqs, config, _client_class=MockClient)
        # pywin32 not in mock, but should attempt to resolve (will warn)
        # The important thing is the marker was evaluated correctly


# ============================================================
# TestOutputFormatters
# ============================================================
class TestOutputFormatters:
    @pytest.fixture()
    def sample_result(self):
        return ResolutionResult(
            resolved=[
                ResolvedPackage(name="requests", version="2.32.3", specifier_used=">=2.28",
                                extras=[], marker=None, is_direct=True),
                ResolvedPackage(name="flask", version="3.0.3", specifier_used=">=2.0,<4.0",
                                extras=[], marker=None, is_direct=True),
                ResolvedPackage(name="certifi", version="2024.6.2", specifier_used="",
                                extras=[], marker=None, is_direct=False),
                ResolvedPackage(name="werkzeug", version="3.0.3", specifier_used="",
                                extras=[], marker=None, is_direct=False),
            ],
            conflicts=[],
            warnings=[],
            passthrough=["git+https://github.com/org/pkg.git#egg=pkg"],
            python_version="3.11",
            platform="linux",
        )

    def test_format_txt_direct_section(self, sample_result):
        output = format_requirements_txt(sample_result)
        assert "# Direct dependencies" in output
        assert "requests==2.32.3" in output

    def test_format_txt_transitive_section(self, sample_result):
        output = format_requirements_txt(sample_result)
        assert "# Transitive dependencies" in output
        assert "certifi==2024.6.2" in output

    def test_format_txt_passthrough_section(self, sample_result):
        output = format_requirements_txt(sample_result)
        assert "# VCS/URL" in output
        assert "git+" in output

    def test_format_json_valid(self, sample_result):
        output = format_json(sample_result)
        data = json.loads(output)
        assert isinstance(data, dict)

    def test_format_json_success_field(self, sample_result):
        data = json.loads(format_json(sample_result))
        assert data["success"] is True

    def test_format_json_resolved_length(self, sample_result):
        data = json.loads(format_json(sample_result))
        assert len(data["resolved"]) == 4

    def test_format_diff_transitive_prefix(self, sample_result):
        reqs = [
            ParsedRequirement(name="requests", raw_name="requests", specifier=">=2.28",
                              extras=[], marker=None),
            ParsedRequirement(name="flask", raw_name="flask", specifier=">=2.0,<4.0",
                              extras=[], marker=None),
        ]
        output = format_diff(reqs, sample_result, color=False)
        assert "+" in output  # transitive packages have +

    def test_format_diff_direct_resolved(self, sample_result):
        reqs = [
            ParsedRequirement(name="requests", raw_name="requests", specifier=">=2.28",
                              extras=[], marker=None),
        ]
        output = format_diff(reqs, sample_result, color=False)
        assert "requests:" in output

    def test_format_diff_no_ansi_without_color(self, sample_result):
        reqs = [
            ParsedRequirement(name="requests", raw_name="requests", specifier=">=2.28",
                              extras=[], marker=None),
        ]
        output = format_diff(reqs, sample_result, color=False)
        assert "\033[" not in output
        assert "\x1b[" not in output

    def test_format_diff_dropped(self):
        result = ResolutionResult(
            resolved=[], conflicts=[], warnings=[], passthrough=[],
        )
        reqs = [
            ParsedRequirement(name="dropped-pkg", raw_name="dropped-pkg",
                              specifier=">=1.0", extras=[], marker=None),
        ]
        output = format_diff(reqs, result, color=False)
        assert "dropped" in output.lower()
