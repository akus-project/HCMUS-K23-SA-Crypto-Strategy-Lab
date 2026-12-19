from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
GUARD = (
    "github.event_name == 'push' && "
    "(github.ref == 'refs/heads/main' || github.ref == 'refs/heads/dev')"
)


def test_publication_requires_successful_main_or_dev_ci_with_scoped_permissions() -> None:
    ci = yaml.load(
        (ROOT / ".github/workflows/analyze-code.yml").read_text(), Loader=yaml.BaseLoader
    )
    assert ci["name"] == "Analyze Code"
    assert ci["on"]["push"]["branches"] == ["main", "dev"]
    call = ci["jobs"]["build-and-publish"]
    assert call["if"] == GUARD
    assert set(call["needs"]) == {"spec", "lint", "unit", "integration", "build", "web", "docs"}
    assert call["permissions"] == {"contents": "read", "packages": "write"}
    assert ci["permissions"] == {"contents": "read"}
    workflow = yaml.load((ROOT / call["uses"]).read_text(), Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"workflow_call"}
    job = workflow["jobs"]["publish"]
    assert job["if"] == GUARD
    assert job["timeout-minutes"] == "30"
    assert job["permissions"] == call["permissions"]


@pytest.mark.parametrize("image,context", [("backend", "."), ("web", "./web")])
@pytest.mark.parametrize("failure", ["", "build", "login", "push"])
def test_publication_commands_stop_on_failure(
    tmp_path: Path, image: str, context: str, failure: str
) -> None:
    workflow = yaml.load(
        (ROOT / ".github/workflows/build-publish-images.yml").read_text(), Loader=yaml.BaseLoader
    )
    job = workflow["jobs"]["publish"]
    entry = next(row for row in job["strategy"]["matrix"]["include"] if row["image"] == image)
    assert entry["context"] == context
    docker = (
        'docker() {\nprintf "%s\\n" "$*" >> "$DOCKER_LOG"\n'
        'if [ "$1" = "$FAIL_DOCKER" ]; then return 1; fi\n'
        'if [ "$1" = login ]; then cat > /dev/null; fi\n}\n'
    )
    log = tmp_path / "docker.log"
    sha = "a" * 40
    result = subprocess.run(
        [
            "bash",
            "--noprofile",
            "--norc",
            "-e",
            "-o",
            "pipefail",
            "-c",
            docker + job["steps"][-1]["run"],
        ],
        env={
            **os.environ,
            "DOCKER_LOG": str(log),
            "FAIL_DOCKER": failure,
            "GITHUB_REPOSITORY": "Owner/Mixed-Repo",
            "GITHUB_SHA": sha,
            "GITHUB_ACTOR": "test-actor",
            "GITHUB_SERVER_URL": "https://github.com",
            "GHCR_TOKEN": "synthetic-test-token",
            "IMAGE_NAME": image,
            "BUILD_CONTEXT": entry["context"],
            "DOCKERFILE": entry["dockerfile"],
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == (1 if failure else 0), result.stderr
    commands = log.read_text().splitlines()
    operations = [line.split()[0] for line in commands]
    expected = ["build", "login", "push", "push"]
    if failure:
        expected = expected[: expected.index(failure) + 1]
    assert operations == expected
    image_ref = f"ghcr.io/owner/mixed-repo/{image}"
    assert f"--file {entry['dockerfile']}" in commands[0]
    assert f"--tag {image_ref}:sha-{sha}" in commands[0]
    assert commands[0].endswith(f" {context}")
    if not failure:
        assert commands[-2:] == [f"push {image_ref}:sha-{sha}", f"push {image_ref}:latest"]
    assert "synthetic-test-token" not in log.read_text()
