"""Explicit search stop conditions and observable progress."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True, slots=True)
class SearchLimits:
    max_candidates: int | None = None
    max_duration_seconds: float | None = None
    max_no_improvement: int | None = None

    def __post_init__(self) -> None:
        if all(
            value is None
            for value in (self.max_candidates, self.max_duration_seconds, self.max_no_improvement)
        ):
            raise ValueError("at least one search stop condition is required")
        for name in ("max_candidates", "max_no_improvement"):
            value = getattr(self, name)
            if value is not None and (type(value) is not int or value < 1):
                raise ValueError(f"{name} must be a positive integer")
        duration = self.max_duration_seconds
        if duration is not None and (
            isinstance(duration, bool)
            or not isinstance(duration, (int, float))
            or not isfinite(duration)
            or duration <= 0
        ):
            raise ValueError("max_duration_seconds must be positive and finite")


class SearchProgress:
    def __init__(self, limits: SearchLimits) -> None:
        self.limits = limits
        self.tested = 0
        self.best: float | None = None
        self.no_improvement = 0
        self.stop_reason: str | None = None

    def check(self, *, elapsed_seconds: float) -> str | None:
        if self.stop_reason is not None:
            return self.stop_reason
        if (
            self.limits.max_duration_seconds is not None
            and elapsed_seconds >= self.limits.max_duration_seconds
        ):
            self.stop_reason = "max_duration"
        elif self.limits.max_candidates is not None and self.tested >= self.limits.max_candidates:
            self.stop_reason = "max_candidates"
        elif (
            self.limits.max_no_improvement is not None
            and self.no_improvement >= self.limits.max_no_improvement
        ):
            self.stop_reason = "no_improvement"
        return self.stop_reason

    def observe(self, score: float | None, *, elapsed_seconds: float) -> str | None:
        if self.stop_reason is not None:
            return self.stop_reason
        if score is not None and not isfinite(score):
            raise ValueError("candidate score must be finite")
        self.tested += 1
        if score is not None and (self.best is None or score > self.best):
            self.best = score
            self.no_improvement = 0
        else:
            self.no_improvement += 1
        return self.check(elapsed_seconds=elapsed_seconds)
