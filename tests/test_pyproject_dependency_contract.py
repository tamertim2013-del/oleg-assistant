from __future__ import annotations

import tomllib
from pathlib import Path

from packaging.requirements import Requirement


def test_all_optional_dependencies_are_valid_pep508_requirements():
    pyproject = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    optional = pyproject["project"]["optional-dependencies"]

    parsed = {
        group: [Requirement(item) for item in requirements]
        for group, requirements in optional.items()
    }

    uiax = next(item for item in parsed["desktop_uia"] if item.name == "uia-x")
    assert uiax.url.startswith("git+https://github.com/doucej/uia-x.git@")
    assert str(uiax.marker) == 'sys_platform == "win32"'
