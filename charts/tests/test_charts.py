from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

import yaml

CHARTS = Path(__file__).resolve().parents[1]
TAG = "sha-" + "a" * 40
API_ORIGIN = "http://separate-api.other-space.svc.cluster.local:8000"


def render(chart: str, *extra: str, release: str = "test-release") -> list[dict]:
    settings = {"image.tag": TAG}
    settings.update(
        {"databaseSecret.name": "test-database"} if chart == "api" else {"apiOrigin": API_ORIGIN}
    )
    command = ["helm", "template", release, str(CHARTS / chart), "--namespace", "test-space"]
    for key, value in settings.items():
        if not any(argument.startswith(f"{key}=") for argument in extra):
            command.extend(["--set-string", f"{key}={value}"])
    result = subprocess.run([*command, *extra], text=True, capture_output=True, check=True)
    return [doc for doc in yaml.safe_load_all(result.stdout) if doc]


class ChartTests(unittest.TestCase):
    def test_each_chart_renders_only_its_own_workload_service_and_smoke_test(self) -> None:
        for chart in ("api", "web"):
            with self.subTest(chart=chart):
                docs = render(chart)
                self.assertCountEqual(
                    [doc["kind"] for doc in docs], ["Deployment", "Service", "Pod"]
                )
                workload = next(doc for doc in docs if doc["kind"] == "Deployment")
                self.assertEqual(
                    workload["metadata"]["labels"]["app.kubernetes.io/component"], chart
                )
                self.assertEqual(workload["metadata"]["namespace"], "test-space")
                spec = workload["spec"]["template"]["spec"]
                container = spec["containers"][0]
                image = "backend" if chart == "api" else "web"
                self.assertTrue(container["image"].endswith(f"/{image}:{TAG}"))
                self.assertFalse(spec["automountServiceAccountToken"])
                self.assertTrue(spec["securityContext"]["runAsNonRoot"])
                self.assertTrue(container["securityContext"]["readOnlyRootFilesystem"])
                self.assertFalse(container["securityContext"]["allowPrivilegeEscalation"])
                self.assertEqual(container["securityContext"]["capabilities"]["drop"], ["ALL"])
                if chart == "api":
                    self.assertEqual(workload["spec"]["replicas"], 1)
                    self.assertEqual(workload["spec"]["strategy"]["type"], "Recreate")
                    self.assertEqual(
                        container["env"][0]["valueFrom"]["secretKeyRef"],
                        {
                            "name": "test-database",
                            "key": "DATABASE_URL",
                        },
                    )
                    self.assertEqual(container["livenessProbe"]["httpGet"]["path"], "/healthz")
                    self.assertEqual(container["readinessProbe"]["httpGet"]["path"], "/readyz")
                else:
                    self.assertEqual(
                        container["env"], [{"name": "API_ORIGIN", "value": API_ORIGIN}]
                    )

    def test_separate_releases_select_their_own_pods_and_accept_independent_tags(self) -> None:
        for chart, tag in (("api", "api-version"), ("web", "web-version")):
            with self.subTest(chart=chart):
                docs = render(chart, "--set-string", f"image.tag={tag}", release=f"other-{chart}")
                service = next(doc for doc in docs if doc["kind"] == "Service")
                workload = next(doc for doc in docs if doc["kind"] == "Deployment")
                self.assertEqual(service["metadata"]["name"], f"other-{chart}")
                self.assertEqual(service["spec"]["type"], "ClusterIP")
                self.assertEqual(
                    service["spec"]["selector"], workload["spec"]["selector"]["matchLabels"]
                )
                self.assertEqual(
                    service["spec"]["selector"]["app.kubernetes.io/instance"], f"other-{chart}"
                )
                self.assertTrue(
                    workload["spec"]["template"]["spec"]["containers"][0]["image"].endswith(
                        f":{tag}"
                    )
                )

    def test_existing_pull_secrets_are_forwarded_to_workload_and_test_pods(self) -> None:
        for chart in ("api", "web"):
            for doc in render(chart, "--set-string", "image.pullSecrets[0].name=test-registry"):
                if doc["kind"] in {"Deployment", "Pod"}:
                    spec = (
                        doc["spec"]["template"]["spec"]
                        if doc["kind"] == "Deployment"
                        else doc["spec"]
                    )
                    self.assertEqual(spec["imagePullSecrets"], [{"name": "test-registry"}])

    def test_missing_or_invalid_values_are_rejected_by_each_schema(self) -> None:
        for chart in ("api", "web"):
            required = "databaseSecret.name=" if chart == "api" else "apiOrigin="
            for override in ("image.tag=", required, "image.tag=123"):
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


if __name__ == "__main__":
    unittest.main()
