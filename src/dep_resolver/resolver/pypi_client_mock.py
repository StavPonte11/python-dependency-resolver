"""Offline mock PyPI client for tests and demos. 50+ packages with realistic data."""
from __future__ import annotations
import asyncio
from typing import Any, Optional
from packaging.version import Version

# --- Package registry: {name: {version: {requires_dist: [...], requires_python: str|None}}} ---
# Top 2 versions have full metadata; others have empty requires_dist.
_VERSIONS: dict[str, list[str]] = {}
_META: dict[str, dict[str, dict[str, Any]]] = {}

def _add(name: str, versions: list[str], meta: dict[str, dict[str, Any]] | None = None) -> None:
    _VERSIONS[name] = versions
    if meta:
        _META[name] = meta

# ===== Web frameworks =====
_add("flask", ["3.0.3","3.0.2","3.0.1","3.0.0","2.3.3","2.3.2","2.2.5"], {
    "3.0.3": {"requires_dist": ["werkzeug>=3.0.0","jinja2>=3.1.2","itsdangerous>=2.1.2","click>=8.1.3","blinker>=1.6.2","importlib-metadata>=3.6.0; python_version < '3.10'"], "requires_python": ">=3.8"},
    "3.0.2": {"requires_dist": ["werkzeug>=3.0.0","jinja2>=3.1.2","itsdangerous>=2.1.2","click>=8.1.3","blinker>=1.6.2"], "requires_python": ">=3.8"},
})
_add("django", ["5.0.6","5.0.5","5.0.4","5.0.3","4.2.13","4.2.12","4.2.11"], {
    "5.0.6": {"requires_dist": ["asgiref>=3.7.0,<4","sqlparse>=0.3.1"], "requires_python": ">=3.10"},
    "5.0.5": {"requires_dist": ["asgiref>=3.7.0,<4","sqlparse>=0.3.1"], "requires_python": ">=3.10"},
})
_add("fastapi", ["0.111.0","0.110.3","0.110.2","0.110.1","0.110.0","0.109.2"], {
    "0.111.0": {"requires_dist": ["starlette>=0.37.2,<0.38.0","pydantic>=1.7.4,!=1.8,!=1.8.1,<3.0.0","typing-extensions>=4.8.0"], "requires_python": ">=3.8"},
    "0.110.3": {"requires_dist": ["starlette>=0.37.2,<0.38.0","pydantic>=1.7.4","typing-extensions>=4.8.0"], "requires_python": ">=3.8"},
})
_add("starlette", ["0.37.2","0.37.1","0.37.0","0.36.3","0.36.2"], {
    "0.37.2": {"requires_dist": ["anyio>=3.4.0,<5","typing-extensions>=3.10.0; python_version < '3.10'"], "requires_python": ">=3.8"},
})
_add("djangorestframework", ["3.15.1","3.15.0","3.14.0","3.13.1","3.13.0"], {
    "3.15.1": {"requires_dist": ["django>=4.2"], "requires_python": ">=3.8"},
})

# ===== HTTP =====
_add("requests", ["2.32.3","2.32.2","2.32.1","2.31.0","2.30.0","2.28.2"], {
    "2.32.3": {"requires_dist": ["charset-normalizer>=2,<4","idna>=2.5,<4","urllib3>=1.21.1,<3","certifi>=2017.4.17"], "requires_python": ">=3.8"},
    "2.32.2": {"requires_dist": ["charset-normalizer>=2,<4","idna>=2.5,<4","urllib3>=1.21.1,<3","certifi>=2017.4.17"], "requires_python": ">=3.8"},
})
_add("httpx", ["0.27.0","0.26.0","0.25.2","0.25.1","0.25.0","0.24.1"], {
    "0.27.0": {"requires_dist": ["anyio","certifi","httpcore==1.*","idna","sniffio"], "requires_python": ">=3.8"},
})
_add("aiohttp", ["3.9.5","3.9.4","3.9.3","3.9.2","3.9.1"], {
    "3.9.5": {"requires_dist": ["aiosignal>=1.1.2","attrs>=17.3.0","frozenlist>=1.1.1","multidict>=4.5,<7.0","yarl>=1.0,<2.0","async-timeout>=4.0,<5.0; python_version < '3.11'"], "requires_python": ">=3.8"},
})
_add("urllib3", ["2.2.1","2.2.0","2.1.0","2.0.7","2.0.6","1.26.18"], {
    "2.2.1": {"requires_dist": [], "requires_python": ">=3.8"},
})
_add("httpcore", ["1.0.5","1.0.4","1.0.3","1.0.2","1.0.1"], {
    "1.0.5": {"requires_dist": ["certifi","h11>=0.13,<0.15"], "requires_python": ">=3.8"},
})

# ===== Templates/Utils =====
_add("werkzeug", ["3.0.3","3.0.2","3.0.1","3.0.0","2.3.8"], {
    "3.0.3": {"requires_dist": ["markupsafe>=2.1.1"], "requires_python": ">=3.8"},
})
_add("jinja2", ["3.1.4","3.1.3","3.1.2","3.1.1","3.1.0"], {
    "3.1.4": {"requires_dist": ["markupsafe>=2.0"], "requires_python": ">=3.7"},
})
_add("markupsafe", ["2.1.5","2.1.4","2.1.3","2.1.2","2.1.1"], {
    "2.1.5": {"requires_dist": [], "requires_python": ">=3.7"},
})
_add("itsdangerous", ["2.2.0","2.1.2","2.1.1","2.1.0","2.0.1"], {
    "2.2.0": {"requires_dist": [], "requires_python": ">=3.8"},
})
_add("blinker", ["1.8.2","1.8.1","1.8.0","1.7.0","1.6.3"], {
    "1.8.2": {"requires_dist": [], "requires_python": ">=3.8"},
})

# ===== CLI =====
_add("click", ["8.1.7","8.1.6","8.1.5","8.1.4","8.1.3","8.0.4"], {
    "8.1.7": {"requires_dist": ["colorama; platform_system == 'Windows'"], "requires_python": ">=3.7"},
})
_add("rich", ["13.7.1","13.7.0","13.6.0","13.5.3","13.5.2"], {
    "13.7.1": {"requires_dist": ["markdown-it-py>=2.2.0","pygments>=2.13.0,<3.0.0"], "requires_python": ">=3.7.0"},
})
_add("typer", ["0.12.3","0.12.2","0.12.1","0.12.0","0.11.1"], {
    "0.12.3": {"requires_dist": ["click>=8.0.0","typing-extensions>=3.7.4.3","rich>=10.11.0","shellingham>=1.3.4"], "requires_python": ">=3.7"},
})
_add("colorama", ["0.4.6","0.4.5","0.4.4","0.4.3","0.4.2"], {
    "0.4.6": {"requires_dist": [], "requires_python": ">=2.7, !=3.0.*, !=3.1.*, !=3.2.*, !=3.3.*, !=3.4.*, !=3.5.*, !=3.6.*"},
})

# ===== Data =====
_add("pydantic", ["2.7.4","2.7.3","2.7.2","2.7.1","2.7.0","2.6.4"], {
    "2.7.4": {"requires_dist": ["annotated-types>=0.4.0","pydantic-core==2.18.4","typing-extensions>=4.6.1"], "requires_python": ">=3.8"},
})
_add("pydantic-core", ["2.18.4","2.18.3","2.18.2","2.18.1","2.18.0"], {
    "2.18.4": {"requires_dist": ["typing-extensions>=4.6.0,!=4.7.0"], "requires_python": ">=3.8"},
})
_add("annotated-types", ["0.7.0","0.6.0","0.5.0","0.4.0","0.3.0"], {
    "0.7.0": {"requires_dist": [], "requires_python": ">=3.8"},
})

# ===== Database =====
_add("sqlalchemy", ["2.0.30","2.0.29","2.0.28","2.0.27","2.0.25","1.4.52"], {
    "2.0.30": {"requires_dist": ["typing-extensions>=4.6.0","greenlet!=0.4.17; (platform_machine == 'aarch64' or platform_machine == 'ppc64le' or platform_machine == 'x86_64' or platform_machine == 'amd64' or platform_machine == 'AMD64' or platform_machine == 'win32' or platform_machine == 'WIN32')"], "requires_python": ">=3.7"},
})
_add("alembic", ["1.13.1","1.13.0","1.12.1","1.12.0","1.11.3"], {
    "1.13.1": {"requires_dist": ["sqlalchemy>=1.3.0","mako","typing-extensions>=4"], "requires_python": ">=3.8"},
})
_add("psycopg2", ["2.9.9","2.9.8","2.9.7","2.9.6","2.9.5"], {
    "2.9.9": {"requires_dist": [], "requires_python": ">=3.7"},
})

# ===== Async/Task Queue =====
_add("celery", ["5.4.0","5.3.6","5.3.5","5.3.4","5.3.1","5.2.7"], {
    "5.4.0": {"requires_dist": ["billiard>=4.2.0,<5.0","click>=8.1.2,<9.0","click-didyoumean>=0.3.0","click-plugins>=1.1.1","click-repl>=0.2.0","kombu>=5.3.4,<6.0","python-dateutil>=2.8.2","tzdata>=2022.7","vine>=5.1.0,<6.0"], "requires_python": ">=3.8"},
})
_add("kombu", ["5.3.7","5.3.6","5.3.5","5.3.4","5.3.3"], {
    "5.3.7": {"requires_dist": ["amqp>=5.1.1,<6.0.0","vine"], "requires_python": ">=3.8"},
})
_add("amqp", ["5.2.0","5.1.1","5.1.0","5.0.9","5.0.6"], {
    "5.2.0": {"requires_dist": ["vine>=5.0.0,<6.0.0"], "requires_python": ">=3.6"},
})
_add("vine", ["5.1.0","5.0.0","4.0.0","3.0.0","1.3.0"], {
    "5.1.0": {"requires_dist": [], "requires_python": ">=3.6"},
})
_add("billiard", ["4.2.0","4.1.0","4.0.2","4.0.1","4.0.0"], {
    "4.2.0": {"requires_dist": [], "requires_python": ">=3.7"},
})
_add("redis", ["5.0.7","5.0.6","5.0.5","5.0.4","5.0.3","5.0.1"], {
    "5.0.7": {"requires_dist": ["async-timeout>=4.0.3; python_full_version < '3.11.3'"], "requires_python": ">=3.7"},
})
_add("async-timeout", ["4.0.3","4.0.2","4.0.1","4.0.0","3.0.1"], {
    "4.0.3": {"requires_dist": [], "requires_python": ">=3.7"},
})

# ===== Data/ML =====
_add("numpy", ["1.26.4","1.26.3","1.26.2","1.26.1","1.25.2","1.25.1","1.24.4"], {
    "1.26.4": {"requires_dist": [], "requires_python": ">=3.9"},
    "1.25.2": {"requires_dist": [], "requires_python": ">=3.9"},
})
_add("pandas", ["2.2.2","2.2.1","2.2.0","2.1.4","2.1.3"], {
    "2.2.2": {"requires_dist": ["numpy>=1.23.2; python_version == '3.11'","numpy>=1.26.0; python_version >= '3.12'","python-dateutil>=2.8.2","pytz>=2020.1","tzdata>=2022.7"], "requires_python": ">=3.9"},
})
_add("scikit-learn", ["1.5.0","1.4.2","1.4.1.post1","1.4.0","1.3.2"], {
    "1.5.0": {"requires_dist": ["numpy>=1.19.5","scipy>=1.6.0","joblib>=1.2.0","threadpoolctl>=3.1.0"], "requires_python": ">=3.9"},
})
_add("scipy", ["1.13.1","1.13.0","1.12.0","1.11.4","1.11.3"], {
    "1.13.1": {"requires_dist": ["numpy>=1.22.4,<2.3"], "requires_python": ">=3.9"},
})
_add("joblib", ["1.4.2","1.4.0","1.3.2","1.3.1","1.3.0"], {
    "1.4.2": {"requires_dist": [], "requires_python": ">=3.8"},
})
_add("threadpoolctl", ["3.5.0","3.4.0","3.3.0","3.2.0","3.1.0"], {
    "3.5.0": {"requires_dist": [], "requires_python": ">=3.8"},
})

# ===== Testing =====
_add("pytest", ["8.2.2","8.2.1","8.2.0","8.1.1","8.0.2","7.4.4","7.4.3"], {
    "8.2.2": {"requires_dist": ["iniconfig","packaging","pluggy>=1.5,<2","tomli>=1; python_version < '3.11'"], "requires_python": ">=3.8"},
})
_add("pluggy", ["1.5.0","1.4.0","1.3.0","1.2.0","1.1.0"], {
    "1.5.0": {"requires_dist": [], "requires_python": ">=3.8"},
})
_add("iniconfig", ["2.0.0","1.1.1","1.1.0","1.0.1","1.0.0"], {
    "2.0.0": {"requires_dist": [], "requires_python": ">=3.7"},
})
_add("pytest-cov", ["5.0.0","4.1.0","4.0.0","3.0.0","2.12.1"], {
    "5.0.0": {"requires_dist": ["pytest>=4.6","coverage>=5.2.1"], "requires_python": ">=3.8"},
})
_add("coverage", ["7.5.3","7.5.2","7.5.1","7.5.0","7.4.4"], {
    "7.5.3": {"requires_dist": [], "requires_python": ">=3.8"},
})

# ===== Auth/Crypto =====
_add("cryptography", ["42.0.8","42.0.7","42.0.5","42.0.4","41.0.7"], {
    "42.0.8": {"requires_dist": ["cffi>=1.12; platform_python_implementation != 'PyPy'"], "requires_python": ">=3.7"},
})
_add("pyjwt", ["2.8.0","2.7.0","2.6.0","2.5.0","2.4.0"], {
    "2.8.0": {"requires_dist": [], "requires_python": ">=3.7"},
})
_add("bcrypt", ["4.1.3","4.1.2","4.1.1","4.1.0","4.0.1"], {
    "4.1.3": {"requires_dist": [], "requires_python": ">=3.7"},
})
_add("cffi", ["1.16.0","1.15.1","1.15.0","1.14.6","1.14.5"], {
    "1.16.0": {"requires_dist": ["pycparser"], "requires_python": ">=3.8"},
})
_add("pycparser", ["2.22","2.21","2.20","2.19","2.18"], {
    "2.22": {"requires_dist": [], "requires_python": ">=3.8"},
})

# ===== Serialization =====
_add("certifi", ["2024.6.2","2024.2.2","2023.11.17","2023.7.22","2023.5.7"], {
    "2024.6.2": {"requires_dist": [], "requires_python": ">=3.6"},
})
_add("charset-normalizer", ["3.3.2","3.3.1","3.3.0","3.2.0","3.1.0"], {
    "3.3.2": {"requires_dist": [], "requires_python": ">=3.7.0"},
})
_add("idna", ["3.7","3.6","3.5","3.4","3.3"], {
    "3.7": {"requires_dist": [], "requires_python": ">=3.5"},
})

# ===== Misc popular =====
_add("packaging", ["24.1","24.0","23.2","23.1","23.0"], {
    "24.1": {"requires_dist": [], "requires_python": ">=3.8"},
})
_add("typing-extensions", ["4.12.2","4.12.1","4.12.0","4.11.0","4.10.0","4.9.0"], {
    "4.12.2": {"requires_dist": [], "requires_python": ">=3.8"},
})
_add("python-dateutil", ["2.9.0.post0","2.8.2","2.8.1","2.8.0","2.7.5"], {
    "2.9.0.post0": {"requires_dist": ["six>=1.5"], "requires_python": ">=2.7, !=3.0.*, !=3.1.*, !=3.2.*"},
})
_add("six", ["1.16.0","1.15.0","1.14.0","1.13.0","1.12.0"], {
    "1.16.0": {"requires_dist": [], "requires_python": ">=2.7, !=3.0.*, !=3.1.*, !=3.2.*"},
})
_add("pytz", ["2024.1","2023.3.post1","2023.3","2023.2","2022.7.1"], {
    "2024.1": {"requires_dist": [], "requires_python": "*"},
})
_add("tzdata", ["2024.1","2023.4","2023.3","2023.2","2022.7"], {
    "2024.1": {"requires_dist": [], "requires_python": ">=2"},
})
_add("importlib-metadata", ["7.1.0","7.0.2","7.0.1","7.0.0","6.11.0"], {
    "7.1.0": {"requires_dist": ["zipp>=0.5"], "requires_python": ">=3.8"},
})
_add("zipp", ["3.19.2","3.19.1","3.18.2","3.18.1","3.17.0"], {
    "3.19.2": {"requires_dist": [], "requires_python": ">=3.8"},
})
_add("tomli", ["2.0.1","2.0.0","1.2.3","1.2.2","1.2.1"], {
    "2.0.1": {"requires_dist": [], "requires_python": ">=3.7"},
})
_add("python-dotenv", ["1.0.1","1.0.0","0.21.1","0.21.0","0.20.0"], {
    "1.0.1": {"requires_dist": [], "requires_python": ">=3.8"},
})
_add("anyio", ["4.4.0","4.3.0","4.2.0","4.1.0","4.0.0","3.7.1"], {
    "4.4.0": {"requires_dist": ["idna>=2.8","sniffio>=1.1","exceptiongroup>=1.0.2; python_version < '3.11'","typing-extensions>=4.1; python_version < '3.11'"], "requires_python": ">=3.8"},
})
_add("sniffio", ["1.3.1","1.3.0","1.2.0","1.1.0","1.0.0"], {
    "1.3.1": {"requires_dist": [], "requires_python": ">=3.7"},
})
_add("h11", ["0.14.0","0.13.0","0.12.0","0.11.0","0.10.0"], {
    "0.14.0": {"requires_dist": [], "requires_python": ">=3.7"},
})
_add("asgiref", ["3.8.1","3.7.2","3.7.1","3.7.0","3.6.0"], {
    "3.8.1": {"requires_dist": ["typing-extensions>=4; python_version < '3.11'"], "requires_python": ">=3.8"},
})
_add("sqlparse", ["0.5.0","0.4.4","0.4.3","0.4.2","0.4.1"], {
    "0.5.0": {"requires_dist": [], "requires_python": ">=3.8"},
})
_add("mako", ["1.3.5","1.3.3","1.3.2","1.3.0","1.2.4"], {
    "1.3.5": {"requires_dist": ["markupsafe>=0.9.2"], "requires_python": ">=3.8"},
})
_add("whitenoise", ["6.7.0","6.6.0","6.5.0","6.4.0","6.3.0"], {
    "6.7.0": {"requires_dist": [], "requires_python": ">=3.8"},
})
_add("sentry-sdk", ["2.5.1","2.5.0","2.4.0","2.3.1","2.3.0"], {
    "2.5.1": {"requires_dist": ["urllib3>=1.26.11","certifi"], "requires_python": ">=3.6"},
})
_add("opentelemetry-api", ["1.25.0","1.24.0","1.23.0","1.22.0","1.21.0"], {
    "1.25.0": {"requires_dist": ["deprecated>=1.2.6","importlib-metadata>=6.0,<=7.1"], "requires_python": ">=3.8"},
})
_add("deprecated", ["1.2.14","1.2.13","1.2.12","1.2.11","1.2.10"], {
    "1.2.14": {"requires_dist": ["wrapt>=1.10,<2"], "requires_python": ">=2.7, !=3.0.*, !=3.1.*, !=3.2.*, !=3.3.*"},
})
_add("wrapt", ["1.16.0","1.15.0","1.14.1","1.14.0","1.13.3"], {
    "1.16.0": {"requires_dist": [], "requires_python": ">=3.6"},
})

# More packages to reach 50+
for pkg_name, pkg_versions in [
    ("attrs", ["23.2.0","23.1.0","22.2.0","22.1.0","21.4.0"]),
    ("pygments", ["2.18.0","2.17.2","2.17.1","2.17.0","2.16.1"]),
    ("markdown-it-py", ["3.0.0","2.2.0","2.1.0","2.0.1","2.0.0"]),
    ("mdurl", ["0.1.2","0.1.1","0.1.0","0.0.1","0.0.0"]),
    ("shellingham", ["1.5.4","1.5.3","1.5.2","1.5.1","1.5.0"]),
    ("click-didyoumean", ["0.3.1","0.3.0","0.2.0","0.1.0","0.0.3"]),
    ("click-plugins", ["1.1.1","1.1.0","1.0.4","1.0.3","1.0.2"]),
    ("click-repl", ["0.3.0","0.2.0","0.1.6","0.1.5","0.1.4"]),
    ("greenlet", ["3.0.3","3.0.2","3.0.1","3.0.0","2.0.2"]),
    ("frozenlist", ["1.4.1","1.4.0","1.3.3","1.3.1","1.3.0"]),
    ("multidict", ["6.0.5","6.0.4","6.0.3","6.0.2","6.0.1"]),
    ("yarl", ["1.9.4","1.9.3","1.9.2","1.9.1","1.9.0"]),
    ("aiosignal", ["1.3.1","1.3.0","1.2.0","1.1.2","1.1.1"]),
    ("exceptiongroup", ["1.2.1","1.2.0","1.1.3","1.1.2","1.1.1"]),
]:
    _add(pkg_name, pkg_versions, {
        pkg_versions[0]: {"requires_dist": [], "requires_python": ">=3.8"},
    })

_add("markdown-it-py", ["3.0.0","2.2.0","2.1.0","2.0.1","2.0.0"], {
    "3.0.0": {"requires_dist": ["mdurl~=0.1"], "requires_python": ">=3.8"},
})


class PyPIClient:
    """Offline mock PyPI client. No network calls."""

    def __init__(self, **kwargs: Any) -> None:
        self.allow_prereleases = kwargs.get("allow_prereleases", False)

    async def __aenter__(self) -> "PyPIClient":
        return self

    async def __aexit__(self, *_: Any) -> None:
        pass

    async def get_available_versions(self, package: str) -> list[str]:
        key = package.lower().replace("_", "-").replace(".", "-")
        versions = _VERSIONS.get(key, [])
        if not self.allow_prereleases:
            result = []
            for v in versions:
                try:
                    if not Version(v).is_prerelease:
                        result.append(v)
                except Exception:
                    result.append(v)
            return result
        return list(versions)

    async def get_dependencies(self, package: str, version: str) -> tuple[list[str], str | None]:
        key = package.lower().replace("_", "-").replace(".", "-")
        pkg_meta = _META.get(key, {})
        ver_meta = pkg_meta.get(version, {})
        return ver_meta.get("requires_dist", []), ver_meta.get("requires_python")

    async def get_version_metadata(self, package: str, version: str) -> dict | None:
        key = package.lower().replace("_", "-").replace(".", "-")
        pkg_meta = _META.get(key, {})
        if version in pkg_meta:
            return pkg_meta[version]
        if key in _VERSIONS:
            return {"requires_dist": [], "requires_python": ">=3.8"}
        return None
