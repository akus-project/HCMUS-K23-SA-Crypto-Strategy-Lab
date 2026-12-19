from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]


def test_deployment_requires_successful_same_repository_main_push() -> None:
    workflow = yaml.load(
        (ROOT / ".github/workflows/deploy-killercoda-dev.yml").read_text(), Loader=yaml.BaseLoader
    )
    assert workflow["on"] == {
        "workflow_run": {
            "workflows": ["Analyze Code"],
            "types": ["completed"],
            "branches": ["main"],
        }
    }
    job = workflow["jobs"]["deploy"]
    for condition in (
        "github.event.workflow_run.conclusion == 'success'",
        "github.event.workflow_run.event == 'push'",
        "github.event.workflow_run.head_branch == 'main'",
        "github.event.workflow_run.head_repository.full_name == github.repository",
    ):
        assert condition in job["if"]
    assert job["runs-on"] == ["self-hosted", "linux", "x64", "killercoda-dev"]
    assert job["timeout-minutes"] == "20"
    assert workflow["permissions"] == {"contents": "read", "packages": "read"}
    assert workflow["concurrency"]["cancel-in-progress"] == "false"
    assert job["steps"][0]["with"]["ref"] == "${{ github.event.workflow_run.head_sha }}"
    assert job["env"]["DEPLOY_SHA"] == "${{ github.event.workflow_run.head_sha }}"
    overlay = (ROOT / ".github/deploy/killercoda-dev.compose.yml").read_text()
    assert ":latest" not in overlay
    assert "/backend:sha-${DEPLOY_SHA:?" in overlay
    assert "/web:sha-${DEPLOY_SHA:?" in overlay


@pytest.mark.parametrize(
    "failure,count", [("", 6), ("login", 1), ("pull", 3), ("up", 4), ("readyz", 5), ("secret", 0)]
)
def test_deployment_stops_on_errors(tmp_path: Path, failure: str, count: int) -> None:
    workflow = yaml.load(
        (ROOT / ".github/workflows/deploy-killercoda-dev.yml").read_text(), Loader=yaml.BaseLoader
    )
    step = next(
        s for s in workflow["jobs"]["deploy"]["steps"] if s["name"] == "Deploy verified images"
    )
    commands = tmp_path / "commands"
    shell = (
        'record() { printf "%s\\n" "$*" >> "$COMMAND_LOG"; '
        'if [[ -n "$FAIL_OPERATION" && "$*" == *"$FAIL_OPERATION"* ]]; then return 17; fi; }\n'
        'docker() { if [[ "$1" == login ]]; then cat > /dev/null; fi; record docker "$@"; }\n'
        'curl() { record curl "$@"; }\n'
    )
    result = subprocess.run(
        ["bash", "-e", "-o", "pipefail", "-c", shell + step["run"]],
        env={
            **os.environ,
            "COMMAND_LOG": str(commands),
            "FAIL_OPERATION": "" if failure == "secret" else failure,
            "DOCKER_CONFIG": str(tmp_path / "docker-config"),
            "DB_ADMIN_PASSWORD": "" if failure == "secret" else "synthetic-admin",
            "DB_PASSWORD": "synthetic-app",
            "DB_MIGRATION_PASSWORD": "synthetic-migration",
            "GHCR_TOKEN": "synthetic-token",
            "GITHUB_ACTOR": "test-actor",
            "GITHUB_REPOSITORY": "Owner/Repo",
            "DEPLOY_SHA": "a" * 40,
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert (result.returncode != 0) == bool(failure), result.stderr
    lines = commands.read_text().splitlines() if commands.exists() else []
    assert len(lines) == count
    if not failure:
        assert "--no-build --wait --wait-timeout 180" in lines[3]
        assert lines[4].endswith("http://127.0.0.1:8000/readyz")
        assert lines[5].endswith("http://127.0.0.1:4173/")
    assert not any("synthetic-" in line for line in lines)
