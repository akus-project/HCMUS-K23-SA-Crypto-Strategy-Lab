"""Prometheus exposition for measured PostgreSQL search, trace and model queue state."""

from __future__ import annotations

from typing import TYPE_CHECKING

from lab.search.queue import JOB_CLASSES, QueueMetrics

if TYPE_CHECKING:
    from lab.news.classification import ClassificationBacklog

JOB_STATES = ("queued", "running", "succeeded", "failed")
CLASSIFICATION_JOB_STATES = ("queued", "running", "succeeded", "failed")
HISTOGRAM_BUCKETS = (1, 5, 15, 30, 60, 300)


def render_queue_metrics(metrics: QueueMetrics) -> str:
    lines = [
        "# HELP csl_queue_jobs Current PostgreSQL jobs by class and state.",
        "# TYPE csl_queue_jobs gauge",
    ]
    for job_class in JOB_CLASSES:
        for state in JOB_STATES:
            value = metrics.jobs.get((job_class, state), 0)
            lines.append(f'csl_queue_jobs{{job_class="{job_class}",state="{state}"}} {value}')

    lines.extend(
        (
            "# HELP csl_queue_oldest_ready_job_age_seconds Age of the oldest ready job.",
            "# TYPE csl_queue_oldest_ready_job_age_seconds gauge",
        )
    )
    for job_class in JOB_CLASSES:
        age_seconds = metrics.oldest_ready_seconds.get(job_class, 0.0)
        lines.append(
            f'csl_queue_oldest_ready_job_age_seconds{{job_class="{job_class}"}} {age_seconds:g}'
        )

    lines.extend(
        (
            "# HELP csl_queue_job_attempts Attempts recorded on jobs in each state.",
            "# TYPE csl_queue_job_attempts gauge",
        )
    )
    for job_class in JOB_CLASSES:
        for state in JOB_STATES:
            value = metrics.attempts.get((job_class, state), 0)
            lines.append(
                f'csl_queue_job_attempts{{job_class="{job_class}",state="{state}"}} {value}'
            )

    for metric_name, help_text, values in (
        (
            "csl_queue_candidate_failures",
            "Completed candidate evaluations with an outcome failure.",
            metrics.candidate_failures,
        ),
        (
            "csl_queue_infrastructure_failures",
            "Jobs terminally failed by infrastructure or worker errors.",
            metrics.infrastructure_failures,
        ),
    ):
        lines.extend((f"# HELP {metric_name} {help_text}", f"# TYPE {metric_name} gauge"))
        for job_class in JOB_CLASSES:
            lines.append(f'{metric_name}{{job_class="{job_class}"}} {values.get(job_class, 0)}')

    if metrics.durations:
        lines.extend(
            (
                "# HELP csl_queue_job_duration_seconds Terminal job execution duration.",
                "# TYPE csl_queue_job_duration_seconds histogram",
            )
        )
    for job_class in JOB_CLASSES:
        for outcome in ("success", "candidate_failure", "infrastructure_failure"):
            histogram = metrics.durations.get((job_class, outcome))
            if histogram is None:
                continue
            for bucket, count in zip(HISTOGRAM_BUCKETS, histogram.bucket_counts, strict=True):
                lines.append(
                    f'csl_queue_job_duration_seconds_bucket{{job_class="{job_class}",'
                    f'outcome="{outcome}",le="{bucket}"}} {count}'
                )
            lines.extend(
                (
                    f'csl_queue_job_duration_seconds_bucket{{job_class="{job_class}",'
                    f'outcome="{outcome}",le="+Inf"}} {histogram.count}',
                    f'csl_queue_job_duration_seconds_sum{{job_class="{job_class}",'
                    f'outcome="{outcome}"}} {histogram.total_seconds:g}',
                    f'csl_queue_job_duration_seconds_count{{job_class="{job_class}",'
                    f'outcome="{outcome}"}} {histogram.count}',
                )
            )
    return "\n".join(lines) + "\n"


def render_classification_metrics(backlog: ClassificationBacklog) -> str:
    lines = [
        "# HELP csl_classification_jobs Current classification jobs by state.",
        "# TYPE csl_classification_jobs gauge",
    ]
    for state in CLASSIFICATION_JOB_STATES:
        lines.append(f'csl_classification_jobs{{state="{state}"}} {backlog.jobs.get(state, 0)}')
    lines.extend(
        (
            "# HELP csl_classification_unclassified_articles "
            "Stored articles lacking a classification for the active model.",
            "# TYPE csl_classification_unclassified_articles gauge",
            f"csl_classification_unclassified_articles {backlog.unclassified}",
            "# HELP csl_classification_oldest_ready_job_age_seconds "
            "Age of the oldest ready classification job.",
            "# TYPE csl_classification_oldest_ready_job_age_seconds gauge",
            f"csl_classification_oldest_ready_job_age_seconds {backlog.oldest_ready_seconds:g}",
        )
    )
    if backlog.failure_categories:
        lines.extend(
            (
                "# HELP csl_classification_failure_jobs "
                "Classification jobs awaiting retry or failed by bounded category.",
                "# TYPE csl_classification_failure_jobs gauge",
            )
        )
        for category in sorted(backlog.failure_categories):
            lines.append(
                f'csl_classification_failure_jobs{{failure_category="{category}"}} '
                f"{backlog.failure_categories[category]}"
            )
    return "\n".join(lines) + "\n"
