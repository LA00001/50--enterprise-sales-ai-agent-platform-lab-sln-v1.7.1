from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_release_version_is_single_source_of_truth() -> None:
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    assert version == "1.7.1"

    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    python_version = (ROOT / "src/enterprise_sales_ai_lab/version.py").read_text(encoding="utf-8")
    launcher = (ROOT / "launcher/EnterpriseSalesAIAgentLab.Launcher/Program.cs").read_text(encoding="utf-8")
    manifest = (ROOT / "launcher/EnterpriseSalesAIAgentLab.Launcher/app.manifest").read_text(encoding="utf-8")

    assert f'version = "{version}"' in pyproject
    assert f'__version__ = "{version}"' in python_version
    assert f'LauncherBuildVersion = "{version}"' in launcher
    assert f'version="{version}.0"' in manifest
    assert "ReadProjectVersion" in launcher
    assert "Несовпадение версий" in launcher


def test_launcher_no_stale_packaging_version() -> None:
    launcher_root = ROOT / "launcher/EnterpriseSalesAIAgentLab.Launcher"
    active_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in launcher_root.rglob("*")
        if path.is_file() and path.suffix in {".cs", ".csproj", ".manifest", ".json"}
    )
    assert not re.search(r'1\.5\.[0-4](?:\.0)?', active_text)
