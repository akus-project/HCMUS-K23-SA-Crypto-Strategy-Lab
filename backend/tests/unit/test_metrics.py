from lab.metrics import render_queue_metrics
from lab.search.queue import DurationHistogram, QueueMetrics


def test_queue_metrics_separate_candidate_and_infrastructure_failures() -> None:
    rendered = render_queue_metrics(
        QueueMetrics(
            jobs={("candidate_evaluation", "succeeded"): 2, ("search_step", "failed"): 1},
            oldest_ready_seconds={"candidate_evaluation": 12.5},
            attempts={("candidate_evaluation", "succeeded"): 3},
            candidate_failures={"candidate_evaluation": 1},
            infrastructure_failures={"search_step": 1},
            durations={
                ("candidate_evaluation", "candidate_failure"): DurationHistogram(
                    bucket_counts=(0, 0, 0, 1, 1, 1), total_seconds=2, count=1
                ),
                ("search_step", "infrastructure_failure"): DurationHistogram(
                    bucket_counts=(0, 0, 0, 0, 0, 1), total_seconds=4, count=1
                ),
            },
        )
    )

    assert 'csl_queue_candidate_failures{job_class="candidate_evaluation"} 1' in rendered
    assert (
        'csl_queue_job_attempts{job_class="candidate_evaluation",state="succeeded"} 3' in rendered
    )
    assert 'csl_queue_infrastructure_failures{job_class="search_step"} 1' in rendered
    assert (
        'csl_queue_job_duration_seconds_count{job_class="candidate_evaluation",'
        'outcome="candidate_failure"} 1'
    ) in rendered
    assert (
        'csl_queue_job_duration_seconds_count{job_class="search_step",'
        'outcome="infrastructure_failure"} 1'
    ) in rendered


def test_queue_metrics_render_zero_depth_without_job_labels() -> None:
    rendered = render_queue_metrics(
        QueueMetrics(
            jobs={},
            oldest_ready_seconds={},
            attempts={},
            candidate_failures={},
            infrastructure_failures={},
            durations={},
        )
    )

    assert 'csl_queue_jobs{job_class="search_step",state="queued"} 0' in rendered
    assert 'csl_queue_oldest_ready_job_age_seconds{job_class="candidate_evaluation"} 0' in rendered
    assert "job_id" not in rendered
    assert "run_id" not in rendered
