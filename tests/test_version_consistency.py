from __future__ import annotations

import tomllib
from importlib.metadata import version
from pathlib import Path

import ai_company
from ai_company.api import app


def test_project_package_metadata_and_api_versions_match():
    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    expected = project["project"]["version"]

    assert ai_company.__version__ == expected
    assert version("ai-business-ecosystem") == expected
    assert app.version == expected
