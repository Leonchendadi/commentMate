from __future__ import annotations

import os
from pathlib import Path

from commentmate.runtime_env import load_runtime_env


def test_load_runtime_env_keeps_process_env_priority(
    tmp_path: Path, monkeypatch: object
) -> None:
    system_env = tmp_path / "commentmate.env"
    project_root = tmp_path / "project"
    project_root.mkdir()
    project_env = project_root / ".env"
    system_env.write_text(
        "OPENAI_API_KEY=from-system\nOPENAI_MODEL=system-model\nOPENAI_BASE_URL=https://system.example/v1\n",
        encoding="utf-8",
    )
    project_env.write_text(
        "OPENAI_API_KEY=from-project\nOPENAI_MODEL=project-model\nOPENAI_BASE_URL=https://project.example/v1\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("OPENAI_MODEL", "from-process")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)

    load_runtime_env(project_root=project_root, system_env_path=system_env)

    assert os.environ["OPENAI_API_KEY"] == "from-project"
    assert os.environ["OPENAI_MODEL"] == "from-process"
    assert os.environ["OPENAI_BASE_URL"] == "https://project.example/v1"


def test_load_runtime_env_lets_project_env_override_system_file(
    tmp_path: Path, monkeypatch: object
) -> None:
    system_env = tmp_path / "commentmate.env"
    project_root = tmp_path / "project"
    project_root.mkdir()
    project_env = project_root / ".env"
    system_env.write_text("OPENAI_MODEL=system-model\n", encoding="utf-8")
    project_env.write_text("OPENAI_MODEL=project-model\n", encoding="utf-8")
    monkeypatch.delenv("OPENAI_MODEL", raising=False)

    load_runtime_env(project_root=project_root, system_env_path=system_env)

    assert os.environ["OPENAI_MODEL"] == "project-model"
