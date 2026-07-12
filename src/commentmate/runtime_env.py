"""Runtime environment loading for local development and production."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import dotenv_values


def _default_project_root() -> Path:
    current = Path(__file__).resolve()
    for candidate in [current.parent, *current.parents]:
        if (candidate / "pyproject.toml").exists():
            return candidate
    return Path.cwd()


def _apply_dotenv(
    values: dict[str, str | None],
    original_keys: set[str],
    *,
    override: bool,
) -> None:
    for key, value in values.items():
        if value is None or key in original_keys:
            continue
        if not override and key in os.environ:
            continue
        os.environ[key] = value


def load_runtime_env(
    *,
    project_root: Path | None = None,
    system_env_path: Path | None = None,
) -> None:
    root = project_root or _default_project_root()
    if system_env_path is None and "pytest" in sys.modules:
        system_path: Path | None = None
    else:
        system_path = system_env_path or Path("/etc/commentmate/commentmate.env")
    project_env = root / ".env"
    original_keys = set(os.environ)

    system_exists = False
    if system_path is not None:
        try:
            system_exists = system_path.exists()
        except PermissionError:
            system_exists = False
    if system_exists:
        _apply_dotenv(dict(dotenv_values(system_path)), original_keys, override=False)
    if project_env.exists():
        _apply_dotenv(dict(dotenv_values(project_env)), original_keys, override=True)
