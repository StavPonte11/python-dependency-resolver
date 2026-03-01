dep-resolver/
│
├── .github/
│   └── workflows/
│       └── ci.yml                        # Matrix CI + PyPI publish on release
│
├── plugin/                               # Level 3 — PyCharm Kotlin plugin
│   ├── build.gradle.kts
│   └── src/main/
│       ├── kotlin/com/depresolveridea/
│       │   ├── actions/
│       │   │   └── ResolveAction.kt      # Right-click + Tools menu actions
│       │   └── settings/
│       │       └── DepResolverSettings.kt # Persistent settings + UI panel
│       └── resources/META-INF/
│           └── plugin.xml
│
├── pycharm/                              # Level 1 & 2 — zero-code integrations
│   ├── DepResolver.xml                   # Importable External Tools config
│   ├── mcp_config.json                   # Claude Desktop / MCP config block
│   └── PYCHARM_SETUP.md                  # Setup guide for all 3 levels
│
├── src/
│   └── dep_resolver/                     # The Python package
│       ├── __init__.py                   # Public API: resolve(), __version__, re-exports
│       ├── py.typed                      # PEP 561 typed package marker
│       ├── models.py                     # Dataclasses: ParsedRequirement, ResolvedPackage…
│       ├── cli.py                        # click CLI entry point
│       ├── mcp_server.py                 # MCP stdio server (4 tools)
│       │
│       ├── parser/
│       │   ├── __init__.py
│       │   ├── requirements_txt.py       # ✅ FIXED: editable installs + VCS #egg= bug
│       │   └── pyproject_toml.py         # PEP 621 + Poetry parser
│       │
│       ├── resolver/
│       │   ├── __init__.py
│       │   ├── provider.py               # resolvelib AbstractProvider
│       │   └── pypi_client.py            # Async PyPI client + disk cache
│       │
│       └── output/
│           ├── __init__.py
│           └── formatter.py              # txt / JSON / diff / pyproject patcher
│
├── tests/
│   ├── fixtures/
│   │   ├── sample_requirements.txt           # Original simple fixture
│   │   ├── complex_requirements.txt          # 🆕 25+ real-world packages
│   │   ├── edge_cases_requirements.txt       # 🆕 Continuation lines, ~=, !=, URL, editable
│   │   ├── duplicates_requirements.txt       # 🆕 Same package, multiple specifiers
│   │   ├── specifier_types_requirements.txt  # 🆕 Every PEP 440 operator
│   │   ├── empty_requirements.txt            # 🆕 Comments-only → empty result
│   │   │
│   │   ├── nested_includes/                  # 🆕 3-level -r include tree
│   │   │   ├── main.txt                      #   Level 1
│   │   │   ├── base/
│   │   │   │   ├── core.txt                  #   Level 2
│   │   │   │   └── db.txt                    #   Level 2
│   │   │   └── shared/
│   │   │       └── utils.txt                 #   Level 3
│   │   │
│   │   ├── sample_pyproject.toml             # Original simple fixture
│   │   ├── pyproject_pep621_minimal.toml     # 🆕 Bare minimum PEP 621
│   │   ├── pyproject_pep621_full.toml        # 🆕 Full PEP 621: 4 optional groups, markers
│   │   ├── pyproject_complex_markers.toml    # 🆕 AND/OR/platform/python markers
│   │   ├── pyproject_poetry_basic.toml       # 🆕 Minimal Poetry
│   │   ├── pyproject_poetry_full.toml        # 🆕 Full Poetry: all constraint types + groups
│   │   └── pyproject_poetry_multi_constraint.toml  # 🆕 Array-of-tables constraints
│   │
│   ├── test_parser.py                    # Original tests (kept)
│   ├── test_requirements_txt.py          # 🆕 ~110 tests, 12 classes
│   ├── test_pyproject_toml.py            # 🆕 ~86 tests, 12 classes
│   └── test_resolver.py                  # Original resolver/output tests
│
├── .gitignore
├── CHANGELOG.md
├── CONTRIBUTING.md
├── LICENSE
├── Makefile
├── MANIFEST.in
├── README.md
└── pyproject.toml                        # Single source of truth for packaging