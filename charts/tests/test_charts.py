from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

import yaml

CHARTS = Path(__file__).resolve().parents[1]
TAG = "sha-" + "a" * 40
API_ORIGIN = "http://separate-api.other-space.svc.cluster.local:8000"

SETTINGS = {
    "api": {
        "databaseSecret.name": "test-database",
        "migrationDatabaseSecret.name": "test-migrator",
    },
    "web": {"apiOrigin": API_ORIGIN},
    "postgres": {"auth.secretName": "test-postgres", "init.configMapName": "test-init"},
}


def render(chart: str, *extra: str, release: str = "test-release") -> list[dict]:
    settings = {"image.tag": TAG} if chart != "postgres" else {}
    settings.update(SETTINGS[chart])
    command = ["helm", "template", release, str(CHARTS / chart), "--namespace", "test-space"]
    for key, value in settings.items():
        if not any(argument.startswith(f"{key}=") for argument in extra):
            command.extend(["--set-string", f"{key}={value}"])
    result = subprocess.run([*command, *extra], text=True, capture_output=True, check=True)
    return [doc for doc in yaml.safe_load_all(result.stdout) if doc]


def workload_of(docs: list[dict], kind: str, component: str) -> dict:
    return next(
        doc
        for doc in docs
        if doc["kind"] == kind
        and doc["metadata"]["labels"].get("app.kubernetes.io/component") == component
    )


class ChartTests(unittest.TestCase):
    def test_each_chart_renders_only_its_own_resources(self) -> None:
        expected = {
            "api": ["Deployment", "Deployment", "Service", "Job", "Pod"],
            "web": ["Deployment", "Service", "Pod"],
            "postgres": ["StatefulSet", "Service", "Job", "Pod"],
        }
        for chart, kinds in expected.items():
            with self.subTest(chart=chart):
                docs = render(chart)
                self.assertCountEqual([doc["kind"] for doc in docs], kinds)
                for doc in docs:
                    self.assertEqual(doc["metadata"]["namespace"], "test-space")

    def test_workloads_use_hardened_security_contexts(self) -> None:
        cases = (
            ("api", "Deployment", "api"),
            ("api", "Deployment", "worker"),
            ("web", "Deployment", "web"),
            ("postgres", "StatefulSet", "postgres"),
        )
        for chart, kind, component in cases:
            with self.subTest(chart=chart, component=component):
                workload = workload_of(render(chart), kind, component)
                spec = workload["spec"]["template"]["spec"]
                container = spec["containers"][0]
                self.assertFalse(spec["automountServiceAccountToken"])
                self.assertTrue(spec["securityContext"]["runAsNonRoot"])
                self.assertFalse(container["securityContext"]["allowPrivilegeEscalation"])
                self.assertEqual(container["securityContext"]["capabilities"]["drop"], ["ALL"])
                if component != "postgres":
                    self.assertTrue(container["securityContext"]["readOnlyRootFilesystem"])

    def test_api_chart_renders_api_worker_and_migration(self) -> None:
        docs = render("api")
        api = workload_of(docs, "Deployment", "api")
        self.assertEqual(api["spec"]["replicas"], 1)
        self.assertEqual(api["spec"]["strategy"]["type"], "Recreate")
        container = api["spec"]["template"]["spec"]["containers"][0]
        self.assertTrue(container["image"].endswith(f"/backend:{TAG}"))
        self.assertEqual(
            container["env"][0]["valueFrom"]["secretKeyRef"],
            {"name": "test-database", "key": "DATABASE_URL"},
        )
        self.assertEqual(container["livenessProbe"]["httpGet"]["path"], "/healthz")
        self.assertEqual(container["readinessProbe"]["httpGet"]["path"], "/readyz")
        worker = workload_of(docs, "Deployment", "worker")
        worker_container = worker["spec"]["template"]["spec"]["containers"][0]
        self.assertEqual(worker_container["command"], ["python", "-m", "lab.worker"])
        self.assertEqual(
            worker_container["env"][0]["valueFrom"]["secretKeyRef"],
            {"name": "test-database", "key": "DATABASE_URL"},
        )
        migrate = workload_of(docs, "Job", "api")
        self.assertEqual(
            migrate["metadata"]["annotations"]["helm.sh/hook"], "pre-install,pre-upgrade"
        )
        migrate_container = migrate["spec"]["template"]["spec"]["containers"][0]
        self.assertEqual(
            migrate_container["command"],
            ["alembic", "-c", "/app/migrations/alembic.ini", "upgrade", "head"],
        )
        self.assertEqual(
            migrate_container["env"][0]["valueFrom"]["secretKeyRef"],
            {"name": "test-migrator", "key": "DATABASE_URL"},
        )
        service = next(doc for doc in docs if doc["kind"] == "Service")
        self.assertEqual(service["spec"]["type"], "ClusterIP")
        self.assertEqual(service["spec"]["selector"]["app.kubernetes.io/component"], "api")

    def test_web_chart_exposes_node_port_and_api_origin(self) -> None:
        docs = render("web")
        service = next(doc for doc in docs if doc["kind"] == "Service")
        self.assertEqual(service["spec"]["type"], "NodePort")
        self.assertEqual(service["spec"]["ports"][0]["nodePort"], 30473)
        deployment = workload_of(docs, "Deployment", "web")
        container = deployment["spec"]["template"]["spec"]["containers"][0]
        self.assertEqual(container["env"], [{"name": "API_ORIGIN", "value": API_ORIGIN}])
        docs = render("web", "--set", "nodePort=0")
        service = next(doc for doc in docs if doc["kind"] == "Service")
        self.assertEqual(service["spec"]["type"], "ClusterIP")
        self.assertNotIn("nodePort", service["spec"]["ports"][0])

    def test_postgres_chart_renders_statefulset_bootstrap_and_smoke(self) -> None:
        docs = render("postgres")
        statefulset = workload_of(docs, "StatefulSet", "postgres")
        self.assertEqual(statefulset["spec"]["replicas"], 1)
        container = statefulset["spec"]["template"]["spec"]["containers"][0]
        self.assertIn("postgres:18.1-bookworm@sha256:", container["image"])
        env = {item["name"]: item for item in container["env"]}
        self.assertEqual(
            env["POSTGRES_PASSWORD"]["valueFrom"]["secretKeyRef"],
            {"name": "test-postgres", "key": "POSTGRES_PASSWORD"},
        )
        self.assertEqual(
            env["DB_PASSWORD"]["valueFrom"]["secretKeyRef"],
            {"name": "test-postgres", "key": "DB_PASSWORD"},
        )
        self.assertEqual(
            env["DB_MIGRATION_PASSWORD"]["valueFrom"]["secretKeyRef"],
            {"name": "test-postgres", "key": "DB_MIGRATION_PASSWORD"},
        )
        claims = statefulset["spec"]["volumeClaimTemplates"]
        self.assertEqual(claims[0]["spec"]["resources"]["requests"]["storage"], "1Gi")
        service = next(doc for doc in docs if doc["kind"] == "Service")
        self.assertEqual(service["spec"]["clusterIP"], "None")
        bootstrap = workload_of(docs, "Job", "postgres")
        self.assertEqual(
            bootstrap["metadata"]["annotations"]["helm.sh/hook"], "post-install,post-upgrade"
        )
        self.assertIn(
            "10-create-app-role.sh",
            " ".join(bootstrap["spec"]["template"]["spec"]["containers"][0]["command"]),
        )

    def test_separate_releases_select_their_own_pods_and_accept_independent_tags(self) -> None:
        for chart, tag in (("api", "api-version"), ("web", "web-version")):
            with self.subTest(chart=chart):
                docs = render(chart, "--set-string", f"image.tag={tag}", release=f"other-{chart}")
                service = next(doc for doc in docs if doc["kind"] == "Service")
                workload = workload_of(docs, "Deployment", chart)
                self.assertEqual(service["metadata"]["name"], f"other-{chart}")
                self.assertEqual(
                    service["spec"]["selector"], workload["spec"]["selector"]["matchLabels"]
                )
                self.assertEqual(
                    service["spec"]["selector"]["app.kubernetes.io/instance"], f"other-{chart}"
                )
                image = workload["spec"]["template"]["spec"]["containers"][0]["image"]
                self.assertTrue(image.endswith(f":{tag}"))

    def test_existing_pull_secrets_are_forwarded_to_workload_and_test_pods(self) -> None:
        for chart in ("api", "web", "postgres"):
            for doc in render(chart, "--set-string", "image.pullSecrets[0].name=test-registry"):
                if doc["kind"] in {"Deployment", "StatefulSet", "Job", "Pod"}:
                    spec = (
                        doc["spec"]["template"]["spec"]
                        if doc["kind"] in {"Deployment", "StatefulSet", "Job"}
                        else doc["spec"]
                    )
                    self.assertEqual(spec["imagePullSecrets"], [{"name": "test-registry"}])

    def test_missing_or_invalid_values_are_rejected_by_each_schema(self) -> None:
        cases = {
            "api": [
                "databaseSecret.name=",
                "migrationDatabaseSecret.name=",
                "image.tag=",
                "image.tag=123",
            ],
            "web": ["apiOrigin=", "image.tag=", "image.tag=123", "nodePort=not-a-number"],
            "postgres": ["auth.secretName=", "init.configMapName=", "image.tag="],
        }
        for chart, overrides in cases.items():
            for override in overrides:
                with self.subTest(chart=chart, override=override):
                    with self.assertRaises(subprocess.CalledProcessError) as error:
                        render(chart, "--set", override)
                    self.assertIn("schema", error.exception.stderr.lower())

    def test_runtime_smoke_test_checks_only_its_own_service(self) -> None:
        for chart, endpoint in (("api", ":8000/readyz"), ("web", ":4173/")):
            with self.subTest(chart=chart):
                pod = next(doc for doc in render(chart) if doc["kind"] == "Pod")
                self.assertEqual(pod["metadata"]["annotations"]["helm.sh/hook"], "test")
                command = " ".join(pod["spec"]["containers"][0]["command"])
                self.assertIn(f"http://test-release{endpoint}", command)
                self.assertEqual(pod["spec"]["restartPolicy"], "Never")
        pod = next(doc for doc in render("postgres") if doc["kind"] == "Pod")
        self.assertEqual(pod["metadata"]["annotations"]["helm.sh/hook"], "test")
        command = " ".join(pod["spec"]["containers"][0]["command"])
        self.assertIn("pg_isready -h test-release", command)
        self.assertEqual(pod["spec"]["restartPolicy"], "Never")


if __name__ == "__main__":
    unittest.main()
