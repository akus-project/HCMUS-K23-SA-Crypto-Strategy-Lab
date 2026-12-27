"""Sequential disposable-stack coordinator for equal-start benchmark trials."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import threading
import time
from pathlib import Path

PROJECT = "csl64-pre-v2-20261226"
ACTIVE_WAIT_SQL = (
    "SELECT count(*) FILTER (WHERE wait_event_type = 'Lock'),"
    " count(*) FILTER (WHERE wait_event_type IS NOT NULL)"
    " FROM pg_stat_activity WHERE backend_type = 'client backend'"
    " AND state = 'active' AND pid <> pg_backend_pid()"
)
COMPOSE = (
    "docker",
    "compose",
    "-p",
    PROJECT,
    "-f",
    "docker-compose.yml",
    "-f",
    "scripts/pre-v2-compose.yaml",
)


def validate_trials(trials: int, *, isolated: bool) -> None:
    if isolated and trials != 1:
        raise ValueError("isolated coordinator must run exactly one trial per fresh stack")
    if not isolated and trials < 3:
        raise ValueError("require at least three repetitions")


def wait_occupancy_seconds(samples: list[tuple[float, int]]) -> float:
    """Estimate waiting backend-seconds using the current sampled count per interval."""
    return sum(
        (current_time - previous_time) * count
        for (previous_time, _), (current_time, count) in zip(samples, samples[1:], strict=False)
    )


def parse_stats(name: str, cpu: str, memory: str) -> dict[str, object]:
    def bytes_of(value: str) -> int:
        match = re.fullmatch(r"([\d.]+)([KMGT]?i?B)", value.strip())
        if match is None:
            raise ValueError(f"unknown Docker memory unit: {value}")
        multiplier = {
            "B": 1,
            "KiB": 1024,
            "MiB": 1024**2,
            "GiB": 1024**3,
            "TiB": 1024**4,
            "kB": 1000,
            "MB": 1000**2,
            "GB": 1000**3,
            "TB": 1000**4,
        }
        return int(float(match[1]) * multiplier[match[2]])

    used, limit = memory.split(" / ", maxsplit=1)
    return {
        "name": name,
        "cpu_percent": float(cpu.rstrip("%")),
        "cgroup_used_bytes": bytes_of(used),
        "limit_bytes": bytes_of(limit),
    }


def scenarios() -> list[tuple[int, int, int, int]]:
    return [
        (workers, runs, count, deadline)
        for count, one, two in ((11, 90, 120), (100, 180, 240), (1000, 360, 900))
        for runs, deadline in ((1, one), (2, two))
        for workers in (1, 3)
    ]


def selected_scenarios(
    candidates: list[int], run_counts: list[int]
) -> list[tuple[int, int, int, int]]:
    return [
        scenario
        for scenario in scenarios()
        if scenario[2] in candidates and scenario[1] in run_counts
    ]


def container_names(workers: int) -> list[str]:
    return [
        f"{PROJECT}-api-1",
        f"{PROJECT}-db-1",
        *[f"{PROJECT}-worker-{number}" for number in range(1, workers + 1)],
    ]


def run(args: list[str], *, capture: bool = False) -> str:
    completed = subprocess.run(args, check=True, text=True, capture_output=capture)
    return completed.stdout if capture else ""


def monitor_resources(
    stop: threading.Event, workers: int, samples: list[dict[str, object]], failures: list[str]
) -> None:
    while not stop.is_set():
        try:
            text = run(
                [
                    "docker",
                    "stats",
                    "--no-stream",
                    "--format",
                    "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}",
                    *container_names(workers),
                ],
                capture=True,
            )
            for line in text.splitlines():
                name, cpu, memory = line.split("|", maxsplit=2)
                samples.append(
                    {"elapsed_monotonic": time.monotonic(), **parse_stats(name, cpu, memory)}
                )
        except (subprocess.CalledProcessError, ValueError) as error:
            failures.append(str(error))
        stop.wait(0.5)


def process_highwater(names: list[str]) -> dict[str, int | None]:
    result: dict[str, int | None] = {}
    for name in names:
        container = f"{PROJECT}-{name}"
        try:
            text = run(
                ["docker", "exec", container, "sh", "-c", "grep '^VmHWM:' /proc/1/status"],
                capture=True,
            )
            result[container] = int(text.split()[1]) * 1024
        except (subprocess.CalledProcessError, IndexError, ValueError):
            result[container] = None
    return result


def measure(
    env_file: Path,
    evidence: Path,
    workers: int,
    runs: int,
    count: int,
    deadline: int,
    trial: int,
    archive_dir: Path | None = None,
    candle_count: int = 120,
) -> dict[str, object]:
    # The project name is fixed so this can never remove unrelated stacks.
    compose = [*COMPOSE[:4], "--env-file", str(env_file), *COMPOSE[4:]]
    run([*compose, "down", "--volumes", "--remove-orphans"])
    values = env_file.read_text(encoding="utf-8").splitlines()
    values = [
        f"BENCHMARK_WORKER_CPUS={3 // workers}"
        if line.startswith("BENCHMARK_WORKER_CPUS=")
        else f"BENCHMARK_WORKER_MEMORY={1536 // workers}m"
        if line.startswith("BENCHMARK_WORKER_MEMORY=")
        else line
        for line in values
    ]
    env_file.write_text("\n".join(values) + "\n", encoding="utf-8")
    run(
        [
            *compose,
            "up",
            "-d",
            "--wait",
            "--wait-timeout",
            "90",
            "--scale",
            f"worker={workers}",
            "db",
            "api",
            "worker",
        ]
    )

    def validator(candidate_count: int, output: str, duration: int, run_count: int) -> None:
        archive_args = (
            [
                "--volume",
                f"{archive_dir.resolve()}:/archive:ro",
            ]
            if archive_dir is not None
            else []
        )
        dataset_args = (
            ["--archive-dir", "/archive", "--candle-count", str(candle_count)]
            if archive_dir is not None
            else []
        )
        run(
            [
                *compose,
                "--profile",
                "tools",
                "run",
                "--rm",
                "--no-deps",
                "--volume",
                f"{evidence.resolve()}:/evidence",
                *archive_args,
                "validator",
                "/app/.venv/bin/python",
                "/workspace/scripts/pre_v2_search.py",
                "--isolated-trial",
                "--candidates",
                str(candidate_count),
                "--runs",
                str(run_count),
                "--trials",
                "1",
                "--deadline-seconds",
                str(duration),
                *dataset_args,
                "--out",
                f"/evidence/{output}",
            ]
        )

    # The same 11-candidate run warms each *fresh* database before the measured run.
    validator(11, f"warmup-w{workers}-r{runs}-n{count}-t{trial}.json", 90, 1)
    warmup = json.loads(
        (evidence / f"warmup-w{workers}-r{runs}-n{count}-t{trial}.json").read_text()
    )["trials"][0]
    if warmup["status"] != "complete":
        raise RuntimeError("warmup did not finish; refusing an unequal baseline")
    samples: list[dict[str, object]] = []
    failures: list[str] = []
    stop = threading.Event()
    thread = threading.Thread(
        target=monitor_resources, args=(stop, workers, samples, failures), daemon=True
    )
    name = f"equal-w{workers}-r{runs}-n{count}-t{trial}"
    try:
        thread.start()
        validator(count, name + ".json", deadline, runs)
    finally:
        stop.set()
        thread.join(timeout=15)
    if thread.is_alive():
        raise RuntimeError("Docker resource monitor did not exit")
    highwater = process_highwater(
        ["api-1", *[f"worker-{index}" for index in range(1, workers + 1)]]
    )
    result: dict[str, object] = {
        "source": (
            "pinned Binance Vision BTCUSDT 5m final prefix, not live market data"
            if archive_dir is not None
            else "synthetic deterministic fixture, not historical or live market data"
        ),
        "workers": workers,
        "independent_runs": runs,
        "candidates_per_run": count,
        "trial": trial,
        "worker_budget": "3 CPUs, 1536 MiB total across workers",
        "warmup": warmup,
        "resource_samples": samples,
        "resource_errors": failures,
        "vmhwm_process_bytes": highwater,
        "search": json.loads((evidence / f"{name}.json").read_text())["trials"][0],
    }
    (evidence / (name + "-resources.json")).write_text(json.dumps(result, indent=2) + "\n")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument(
        "--candidates",
        type=int,
        nargs="+",
        choices=(11, 100, 1000),
        default=[11, 100, 1000],
    )
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--runs", type=int, nargs="+", choices=(1, 2), default=[1, 2])
    parser.add_argument("--archive-dir", type=Path)
    parser.add_argument("--candle-count", type=int, default=120)
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("at least one trial required")
    if args.candle_count < 1 or (args.archive_dir is None and args.candle_count != 120):
        parser.error("candle count requires a historical archive")
    args.evidence.mkdir(parents=True, exist_ok=True)
    try:
        for workers, runs, count, deadline in selected_scenarios(args.candidates, args.runs):
            for trial in range(1, args.trials + 1):
                result = measure(
                    args.env_file,
                    args.evidence,
                    workers,
                    runs,
                    count,
                    deadline,
                    trial,
                    args.archive_dir,
                    args.candle_count,
                )
                search = result["search"]
                assert isinstance(search, dict)
                print(
                    f"w{workers} r{runs} n{count} trial{trial}: "
                    f"{search['status']} {search['unique_experiments']}/{search['requested']}",
                    flush=True,
                )
    finally:
        # Preserve the last disposable database for diagnosis but stop its load.
        compose = [*COMPOSE[:4], "--env-file", str(args.env_file), *COMPOSE[4:]]
        run([*compose, "stop", "api", "worker", "db"])


if __name__ == "__main__":
    main()
