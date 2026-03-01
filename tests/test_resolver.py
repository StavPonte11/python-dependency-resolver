"""
Tests for the resolver module.
All PyPI calls are mocked via respx so no network is needed.
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from dep_resolver.models import ParsedRequirement, ResolverConfig


def _make_pypi_response(name: str, versions: dict[str, list[str]]) -> dict:
    """Build a minimal PyPI JSON API response."""
    releases = {
        ver: [{"yanked": False, "filename": f"{name}-{ver}.tar.gz"}]
        for ver in versions
    }
    info = {
        "name": name,
        "version": max(versions.keys()) if versions else "0.0.0",
        "requires_python": None,
        "requires_dist": versions.get(max(versions.keys()) if versions else "0.0.0", []),
    }
    return {"info": info, "releases": releases}


def _make_version_response(name: str, version: str, requires_dist: list[str], requires_python: str | None = None) -> dict:
    return {
        "info": {
            "name": name,
            "version": version,
            "requires_dist": requires_dist,
            "requires_python": requires_python,
        },
        "releases": {},
    }


class TestPyPIClient:
    @pytest.mark.asyncio
    async def test_get_available_versions_filters_yanked(self) -> None:
        from dep_resolver.resolver.pypi_client import PyPIClient

        mock_data = {
            "releases": {
                "2.0.0": [{"yanked": False}],
                "1.9.0": [{"yanked": True}],
                "1.8.0": [{"yanked": False}],
            }
        }

        with patch.object(PyPIClient, "_get_json", new=AsyncMock(return_value=mock_data)):
            async with PyPIClient() as client:
                versions = await client.get_available_versions("requests")

        assert "1.9.0" not in versions
        assert "2.0.0" in versions
        assert "1.8.0" in versions

    @pytest.mark.asyncio
    async def test_get_available_versions_filters_prereleases(self) -> None:
        from dep_resolver.resolver.pypi_client import PyPIClient

        mock_data = {
            "releases": {
                "2.0.0": [{"yanked": False}],
                "2.1.0a1": [{"yanked": False}],
            }
        }

        with patch.object(PyPIClient, "_get_json", new=AsyncMock(return_value=mock_data)):
            async with PyPIClient(allow_prereleases=False) as client:
                versions = await client.get_available_versions("requests")

        assert "2.1.0a1" not in versions
        assert "2.0.0" in versions

    @pytest.mark.asyncio
    async def test_get_available_versions_includes_prereleases_when_allowed(self) -> None:
        from dep_resolver.resolver.pypi_client import PyPIClient

        mock_data = {
            "releases": {
                "2.0.0": [{"yanked": False}],
                "2.1.0a1": [{"yanked": False}],
            }
        }

        with patch.object(PyPIClient, "_get_json", new=AsyncMock(return_value=mock_data)):
            async with PyPIClient(allow_prereleases=True) as client:
                versions = await client.get_available_versions("requests")

        assert "2.1.0a1" in versions

    @pytest.mark.asyncio
    async def test_versions_sorted_descending(self) -> None:
        from dep_resolver.resolver.pypi_client import PyPIClient

        mock_data = {
            "releases": {
                "1.0.0": [{"yanked": False}],
                "3.0.0": [{"yanked": False}],
                "2.0.0": [{"yanked": False}],
            }
        }

        with patch.object(PyPIClient, "_get_json", new=AsyncMock(return_value=mock_data)):
            async with PyPIClient() as client:
                versions = await client.get_available_versions("pkg")

        assert versions[0] == "3.0.0"
        assert versions[-1] == "1.0.0"

    @pytest.mark.asyncio
    async def test_package_not_found_returns_empty(self) -> None:
        from dep_resolver.resolver.pypi_client import PyPIClient

        with patch.object(PyPIClient, "_get_json", new=AsyncMock(return_value=None)):
            async with PyPIClient() as client:
                versions = await client.get_available_versions("nonexistent-pkg-xyz")

        assert versions == []


class TestResolver:
    def _make_req(self, name: str, specifier: str = "", extras: list[str] | None = None) -> ParsedRequirement:
        import re
        return ParsedRequirement(
            name=re.sub(r"[-_.]+", "-", name).lower(),
            raw_name=name,
            specifier=specifier,
            extras=extras or [],
        )

    def test_passthrough_vcs_deps(self) -> None:
        from dep_resolver.resolver.provider import resolve_dependencies

        reqs = [
            ParsedRequirement(
                name="mypackage",
                raw_name="git+https://github.com/org/repo.git#egg=mypackage",
                specifier="",
                is_vcs=True,
                raw_line="git+https://github.com/org/repo.git#egg=mypackage",
            )
        ]
        config = ResolverConfig()

        with patch("dep_resolver.resolver.provider.asyncio.run") as mock_run:
            mock_run.return_value = ({}, [])
            result = resolve_dependencies(reqs, config)

        assert len(result.passthrough) == 1
        assert result.warnings  # should warn about VCS passthrough

    def test_marker_evaluation_skips_wrong_platform(self) -> None:
        from dep_resolver.resolver.provider import resolve_dependencies

        reqs = [
            ParsedRequirement(
                name="pywin32",
                raw_name="pywin32",
                specifier=">=300",
                marker='sys_platform == "win32"',
            )
        ]
        config = ResolverConfig(platform="linux")

        with patch("dep_resolver.resolver.provider.asyncio.run") as mock_run:
            mock_run.return_value = ({}, [])
            result = resolve_dependencies(reqs, config)

        # pywin32 should be skipped on Linux
        assert len(result.warnings) >= 1
        assert any("marker" in w.lower() or "pywin32" in w.lower() for w in result.warnings)

    def test_empty_requirements_returns_empty_result(self) -> None:
        from dep_resolver.resolver.provider import resolve_dependencies

        result = resolve_dependencies([], ResolverConfig())
        assert result.resolved == []
        assert result.conflicts == []
        assert result.success is True


class TestOutputFormatters:
    def _make_result(self) -> "ResolutionResult":
        from dep_resolver.models import ResolutionResult, ResolvedPackage

        return ResolutionResult(
            resolved=[
                ResolvedPackage(name="requests", version="2.31.0", specifier_used=">=2.25", is_direct=True),
                ResolvedPackage(name="urllib3", version="2.0.7", specifier_used="", is_direct=False),
            ],
            conflicts=[],
            warnings=["Test warning"],
            passthrough=[],
            python_version="3.11",
        )

    def test_format_requirements_txt(self) -> None:
        from dep_resolver.output.formatter import format_requirements_txt

        out = format_requirements_txt(self._make_result())
        assert "requests==2.31.0" in out
        assert "urllib3==2.0.7" in out

    def test_format_json_valid(self) -> None:
        from dep_resolver.output.formatter import format_json

        out = format_json(self._make_result())
        data = json.loads(out)
        assert data["meta"]["success"] is True
        assert len(data["resolved"]) == 2

    def test_format_diff(self) -> None:
        from dep_resolver.output.formatter import format_diff
        from dep_resolver.models import ParsedRequirement

        orig = [
            ParsedRequirement(name="requests", raw_name="requests", specifier=">=2.25"),
        ]
        out = format_diff(orig, self._make_result(), color=False)
        assert "requests" in out
        assert "→" in out or "->" in out or "2.31.0" in out

    def test_patch_pyproject_toml_dry_run(self, tmp_path) -> None:
        from dep_resolver.output.formatter import patch_pyproject_toml

        content = '[project]\ndependencies = [\n    "requests>=2.25",\n]\n'
        p = tmp_path / "pyproject.toml"
        p.write_text(content)

        result = self._make_result()
        new_content = patch_pyproject_toml(p, result, dry_run=True)

        # File should be unchanged (dry run)
        assert p.read_text() == content
        # But returned content should have the pin
        assert "2.31.0" in new_content
