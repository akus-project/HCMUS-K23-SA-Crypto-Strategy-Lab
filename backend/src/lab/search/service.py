"""Bounded candidate evaluation independent of its generation method."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass
from time import monotonic
from typing import Protocol

from lab.search.bounds import SearchLimits, SearchProgress
from lab.search.random import Candidate


class CandidateSource(Protocol):
    def generate(self) -> Iterator[Candidate]: ...


@dataclass(frozen=True, slots=True)
class SearchOutcome:
    tested: int
    best: float | None
    stop_reason: str


async def run_search(
    generator: CandidateSource,
    limits: SearchLimits,
    evaluate: Callable[[Candidate], Awaitable[float | None]],
    *,
    clock: Callable[[], float] = monotonic,
) -> SearchOutcome:
    progress = SearchProgress(limits)
    started = clock()
    seen: set[Candidate] = set()
    for candidate in generator.generate():
        if progress.check(elapsed_seconds=clock() - started) is not None:
            break
        if candidate in seen:
            continue
        seen.add(candidate)
        duration_limit = limits.max_duration_seconds
        if duration_limit is None:
            score = await evaluate(candidate)
        else:
            remaining = duration_limit - (clock() - started)
            timeout = asyncio.timeout(remaining)
            try:
                async with timeout:
                    score = await evaluate(candidate)
            except TimeoutError:
                if not timeout.expired():
                    raise
                progress.observe(None, elapsed_seconds=duration_limit)
                break
        if progress.observe(score, elapsed_seconds=clock() - started) is not None:
            break
    return SearchOutcome(progress.tested, progress.best, progress.stop_reason or "space_exhausted")
