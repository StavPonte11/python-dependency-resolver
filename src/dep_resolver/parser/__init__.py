"""Parser package for dep-resolver."""

from dep_resolver.parser.requirements_txt import parse_requirements_txt
from dep_resolver.parser.pyproject_toml import parse_pyproject_toml

__all__ = ["parse_requirements_txt", "parse_pyproject_toml"]
