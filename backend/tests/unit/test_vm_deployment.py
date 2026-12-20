from __future__ import annotations

import os
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = ROOT / ".github/workflows/deploy-vm-dev.yml"


def load_workflow() -> dict:
    return yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)


def step_named(workflow: dict, name: str) -> dict:
    return next(s for s in workflow["jobs"]["deploy"]["steps"] if s["name"] == name)


def bash_path(path: Path) -> str:
    posix = path.as_posix()
    if len(posix) >= 3 and posix[1] == ":":
        return "/" + posix[0].lower() + posix[2:]
    return posix


def test_deployment_requires_successful_same_repository_dev_push() -> None:
    workflow = load_workflow()
    assert workflow["name"] == "Deploy to VM Dev"
    assert workflow["on"] == {
        "workflow_run": {
            "workflows": ["Analyze Code"],
            "types": ["completed"],
            "branches": ["dev"],
        }
    }
    job = workflow["jobs"]["deploy"]
    for condition in (
        "github.event.workflow_run.conclusion == 'success'",
        "github.event.workflow_run.event == 'push'",
        "github.event.workflow_run.head_branch == 'dev'",
        "github.event.workflow_run.head_repository.full_name == github.repository",
    ):
        assert condition in job["if"]
    assert job["runs-on"] == ["self-hosted", "linux", "x64", "instabox-dev"]
    assert job["timeout-minutes"] == "20"
    assert workflow["permissions"] == {"contents": "read", "packages": "read"}
    assert workflow["concurrency"] == {"group": "vm-dev-deploy", "cancel-in-progress": "false"}
    assert job["steps"][0]["with"]["ref"] == "${{ github.event.workflow_run.head_sha }}"
    assert job["env"]["DEPLOY_SHA"] == "${{ github.event.workflow_run.head_sha }}"
    assert job["env"]["NAMESPACE"] == "crypto-strategy-lab-dev"
    assert job["env"]["DB_ADMIN_PASSWORD"] == "${{ secrets.VM_DEV_DB_ADMIN_PASSWORD }}"
    assert job["env"]["DB_PASSWORD"] == "${{ secrets.VM_DEV_DB_PASSWORD }}"
    assert job["env"]["DB_MIGRATION_PASSWORD"] == "${{ secrets.VM_DEV_DB_MIGRATION_PASSWORD }}"
    assert "killercoda" not in WORKFLOW.read_text().lower()
    assert "AZURE_" not in WORKFLOW.read_text()


def test_deployment_prepares_kubeconfig_and_installs_charts_in_order() -> None:
    workflow = load_workflow()
    names = [s["name"] for s in workflow["jobs"]["deploy"]["steps"]]
    prepare_run = step_named(workflow, "Prepare cluster access")["run"]
    assert ".kube/config" in prepare_run
    assert "KUBECONFIG" in prepare_run
    assert names.index("Prepare cluster access") < names.index("Create namespace and secrets")
    ordered = [
        "Create namespace and secrets",
        "Deploy postgres",
        "Deploy api",
        "Deploy web",
        "Run runtime smoke tests",
    ]
    positions = [names.index(name) for name in ordered]
    assert positions == sorted(positions)
    for release, chart in (("postgres", "postgres"), ("api", "api"), ("web", "web")):
        run = step_named(workflow, f"Deploy {release}")["run"]
        assert f"helm upgrade --install {release} ./charts/{chart}" in run
        assert "--wait" in run
        assert '--namespace "$NAMESPACE"' in run
    api_run = step_named(workflow, "Deploy api")["run"]
    assert "image.tag=sha-${DEPLOY_SHA:?Set DEPLOY_SHA}" in api_run
    assert "databaseSecret.name=crypto-strategy-lab-database" in api_run
    assert "migrationDatabaseSecret.name=crypto-strategy-lab-migrator" in api_run
    web_run = step_named(workflow, "Deploy web")["run"]
    assert "apiOrigin=http://api:8000" in web_run
    smoke_run = step_named(workflow, "Run runtime smoke tests")["run"]
    for release in ("postgres", "api", "web"):
        assert f"helm test {release}" in smoke_run
    assert "--logs" not in smoke_run
    report_run = step_named(workflow, "Verify rollout and report URL")["run"]
    assert "loadBalancer.ingress" in report_run
    assert "spec.ports[0].port" in report_run
    assert "GITHUB_STEP_SUMMARY" in report_run


def run_secrets_step(
    tmp_path: Path, admin_password: str
) -> tuple[subprocess.CompletedProcess, list[str]]:
    workflow = load_workflow()
    step = step_named(workflow, "Create namespace and secrets")
    commands = tmp_path / "commands"
    shell = (
        f'export COMMAND_LOG="{bash_path(commands)}" DB_ADMIN_PASSWORD="{admin_password}" '
        'DB_PASSWORD="synthetic-app" DB_MIGRATION_PASSWORD="synthetic-migration" '
        'GHCR_TOKEN="test-token" GITHUB_ACTOR="test-actor" NAMESPACE="crypto-strategy-lab-dev"\n'
        'record() { printf "%s\\n" "$*" >> "$COMMAND_LOG"; }\n'
        'kubectl() { record kubectl "$@"; }\n'
    )
    result = subprocess.run(
        ["bash", "-e", "-o", "pipefail", "-s"],
        input=(shell + step["run"]).encode(),
        env={**os.environ},
        capture_output=True,
        check=False,
    )
    result.stdout = result.stdout.decode()
    result.stderr = result.stderr.decode()
    lines = commands.read_text().splitlines() if commands.exists() else []
    return result, lines


def test_secrets_step_fails_before_kubectl_when_secret_missing(tmp_path: Path) -> None:
    result, lines = run_secrets_step(tmp_path, "")
    assert result.returncode != 0
    assert "VM_DEV_DB_ADMIN_PASSWORD" in result.stderr
    assert lines == []


def test_secrets_step_creates_namespace_secrets_and_configmap(tmp_path: Path) -> None:
    result, lines = run_secrets_step(tmp_path, "synthetic-admin")
    assert result.returncode == 0, result.stderr
    assert len(lines) == 12
    creates = [line for line in lines if " create " in line]
    assert sum("create namespace" in line for line in creates) == 1
    assert sum("create secret generic" in line for line in creates) == 1 + 2
    assert sum("create configmap" in line for line in creates) == 1
    assert sum("create secret docker-registry" in line for line in creates) == 1
    assert not any("synthetic-" in line for line in lines)
