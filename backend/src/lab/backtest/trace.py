"""Fail-closed, in-memory traces for provenance-verified experiments."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Literal
from uuid import UUID

from lab.backtest.engine import SignalObserver, simulate
from lab.backtest.experiments import (
    ENGINE_VERSION,
    ExperimentInput,
    dataset_hash,
    source_revision,
)
from lab.market.history import select_complete_range
from lab.market.models import Candle
from lab.market.scope import TIMEFRAME_MINUTES, validate_market_request
from lab.news.strategy import strategy_uses_sentiment
from lab.strategy.definitions import StrategyDefinition, thaw
from lab.strategy.domain import SentimentInput, Signal, Strategy, StrategyContext
from lab.strategy.registry import StrategyRegistry
from lab.strategy.resolution import DefinitionReader, StrategyDefinitionResolver

_BASELINE_CODE_REVISION = "50fea9f209063f8b55abef41c36b22985e50ff16818ad595d10bad627354bda0"
_PREPARATION_BASELINE_CODE_REVISION = (
    "94cca5c87d1d0656e55dda26c12770e5a8da1bbdc3bf2fa76a4cdbf33d3ec9c8"
)
_REPLAY_COMPATIBLE_FINGERPRINT = "1a100d2a66376482f94621d3bad831375e06fbc2aeb89d6156e0001a38661507"
_PREFIX_VIEW_COMPATIBLE_FINGERPRINT = (
    "1e2996d8efe3990b8138c4e7f1c2ec53aaa18b82a22598cc15c07a159e72a7ea"
)
_DECLARED_INDICATORS_COMPATIBLE_FINGERPRINT = (
    "b253cfc798a0feaf38ea89a870de9739ccf2a0fea33230216f2444fea81d17c6"
)
_OWNER_PERSISTENCE_COMPATIBLE_FINGERPRINT = (
    "dd32b83bf2405bb4a21dc3bb8f99fd1e6f4fa7b08ede6ace66155b88e8398218"
)
_ASOF_SENTIMENT_COMPATIBLE_FINGERPRINT = (
    "83943679bf1fdb65f65a8a4f221c6152b23b8202c086feac7863fa532f489ac1"
)
_REPLAY_COMPATIBLE_FILES = (
    "backtest/engine.py",
    "backtest/indicators.py",
    "backtest/experiments.py",
    "market/history.py",
    "market/models.py",
    "market/scope.py",
    "strategy/builtins.py",
    "strategy/composite.py",
    "strategy/definitions.py",
    "strategy/domain.py",
    "strategy/registry.py",
    "strategy/resolution.py",
)


class TraceUnavailableReason(StrEnum):
    DATASET_MISMATCH = "dataset_mismatch"
    INCOMPLETE_HISTORY = "incomplete_history"
    ENGINE_PROVENANCE_MISMATCH = "engine_provenance_mismatch"
    STRATEGY_IDENTITY_MISMATCH = "strategy_identity_mismatch"
    SENTIMENT_PROVENANCE_MISMATCH = "sentiment_provenance_mismatch"
    TRACE_ARTIFACT_TOO_LARGE = "trace_artifact_too_large"


class TraceUnavailable(ValueError):
    def __init__(self, reason: TraceUnavailableReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class TracePoint:
    candle_open_time: datetime
    signal_close_time: datetime
    next_open_time: datetime
    signal: Signal
    indicators: Mapping[str, float]
    position: str | None


@dataclass(frozen=True, slots=True)
class HistoricalTrace:
    symbol: str
    timeframe: str
    dataset_start: datetime
    dataset_end: datetime
    dataset_hash: str
    points: tuple[TracePoint, ...]


class _PinnedDefinitionReader:
    def __init__(self, definitions: DefinitionReader, root_definition: StrategyDefinition) -> None:
        self._definitions = definitions
        self._root_definition = root_definition

    async def get(self, strategy_id: UUID, version: int) -> StrategyDefinition:
        if (
            strategy_id == self._root_definition.strategy_id
            and version == self._root_definition.version
        ):
            return self._root_definition
        return await self._definitions.get(strategy_id, version)


def _replay_compatibility_fingerprint() -> str:
    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    for name in _REPLAY_COMPATIBLE_FILES:
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update((root / name).read_bytes())
    return digest.hexdigest()


def _verify_engine_provenance(inputs: ExperimentInput) -> None:
    if inputs.engine_version != ENGINE_VERSION:
        raise TraceUnavailable(TraceUnavailableReason.ENGINE_PROVENANCE_MISMATCH)

    try:
        current_revision = source_revision()
    except OSError as error:
        raise TraceUnavailable(TraceUnavailableReason.ENGINE_PROVENANCE_MISMATCH) from error
    if inputs.code_revision == current_revision:
        return
    if inputs.code_revision not in (
        _BASELINE_CODE_REVISION,
        _PREPARATION_BASELINE_CODE_REVISION,
    ):
        raise TraceUnavailable(TraceUnavailableReason.ENGINE_PROVENANCE_MISMATCH)

    try:
        compatible = _replay_compatibility_fingerprint() in (
            _REPLAY_COMPATIBLE_FINGERPRINT,
            _PREFIX_VIEW_COMPATIBLE_FINGERPRINT,
            _DECLARED_INDICATORS_COMPATIBLE_FINGERPRINT,
            _OWNER_PERSISTENCE_COMPATIBLE_FINGERPRINT,
            _ASOF_SENTIMENT_COMPATIBLE_FINGERPRINT,
        )
    except OSError:
        compatible = False
    if not compatible:
        raise TraceUnavailable(TraceUnavailableReason.ENGINE_PROVENANCE_MISMATCH)


def _verify_dataset(inputs: ExperimentInput, candles: Sequence[Candle]) -> None:
    try:
        validate_market_request(
            inputs.symbol,
            inputs.timeframe,
            inputs.dataset_start,
            inputs.dataset_end,
        )
        complete = select_complete_range(
            candles,
            inputs.timeframe,
            inputs.dataset_start,
            inputs.dataset_end,
        )
    except (KeyError, TypeError, ValueError) as error:
        raise TraceUnavailable(TraceUnavailableReason.INCOMPLETE_HISTORY) from error

    if list(candles) != complete:
        raise TraceUnavailable(TraceUnavailableReason.INCOMPLETE_HISTORY)
    if any(
        candle.symbol != inputs.symbol or candle.timeframe != inputs.timeframe for candle in candles
    ):
        raise TraceUnavailable(TraceUnavailableReason.DATASET_MISMATCH)
    try:
        actual_hash = dataset_hash(candles)
    except (TypeError, ValueError) as error:
        raise TraceUnavailable(TraceUnavailableReason.INCOMPLETE_HISTORY) from error
    if actual_hash != inputs.dataset_hash:
        raise TraceUnavailable(TraceUnavailableReason.DATASET_MISMATCH)


async def _resolve_strategy(
    inputs: ExperimentInput,
    definitions: DefinitionReader,
    registry: StrategyRegistry,
) -> Strategy:
    try:
        definition = await definitions.get(inputs.strategy_definition_id, inputs.strategy_version)
    except (KeyError, ValueError) as error:
        raise TraceUnavailable(TraceUnavailableReason.STRATEGY_IDENTITY_MISMATCH) from error

    if (
        definition.strategy_id != inputs.strategy_definition_id
        or definition.version != inputs.strategy_version
        or thaw(definition.parameters) != thaw(inputs.parameters)
    ):
        raise TraceUnavailable(TraceUnavailableReason.STRATEGY_IDENTITY_MISMATCH)

    try:
        return await StrategyDefinitionResolver(
            _PinnedDefinitionReader(definitions, definition), registry
        ).resolve(inputs.strategy_definition_id, inputs.strategy_version)
    except (KeyError, ValueError) as error:
        raise TraceUnavailable(TraceUnavailableReason.STRATEGY_IDENTITY_MISMATCH) from error


def _recorded_sentiment_source(
    provenance: Mapping[str, object] | None,
) -> Callable[[datetime], SentimentInput]:
    if provenance is None:
        raise TraceUnavailable(TraceUnavailableReason.SENTIMENT_PROVENANCE_MISMATCH)
    sentiment = provenance.get("sentiment")
    if not isinstance(sentiment, Mapping):
        raise TraceUnavailable(TraceUnavailableReason.SENTIMENT_PROVENANCE_MISMATCH)
    decisions = sentiment.get("decisions")
    if not isinstance(decisions, (list, tuple)):
        raise TraceUnavailable(TraceUnavailableReason.SENTIMENT_PROVENANCE_MISMATCH)
    recorded: dict[str, SentimentInput] = {}
    try:
        for item in decisions:
            if not isinstance(item, Mapping):
                raise ValueError("sentiment decision must be an object")
            decision = SentimentInput.from_dict(item)
            if not decision.as_of_time:
                raise ValueError("sentiment decision requires as_of_time")
            recorded[decision.as_of_time] = decision
    except (TypeError, ValueError) as error:
        raise TraceUnavailable(TraceUnavailableReason.SENTIMENT_PROVENANCE_MISMATCH) from error

    def resolve(as_of_time: datetime) -> SentimentInput:
        key = as_of_time.astimezone(UTC).isoformat()
        if key not in recorded:
            raise TraceUnavailable(TraceUnavailableReason.SENTIMENT_PROVENANCE_MISMATCH)
        return recorded[key]

    return resolve


async def trace_experiment(
    inputs: ExperimentInput,
    candles: Sequence[Candle],
    definitions: DefinitionReader,
    registry: StrategyRegistry,
    *,
    on_phase: Callable[[Literal["database", "compute"]], None] | None = None,
) -> HistoricalTrace:
    """Replay signals only when the stored experiment identity still matches."""
    _verify_engine_provenance(inputs)
    _verify_dataset(inputs, candles)
    if on_phase is not None:
        on_phase("database")
    strategy = await _resolve_strategy(inputs, definitions, registry)
    sentiment_source = None
    if strategy_uses_sentiment(strategy):
        sentiment_source = _recorded_sentiment_source(inputs.provenance)
    points: list[TracePoint] = []
    interval = timedelta(minutes=TIMEFRAME_MINUTES[inputs.timeframe])

    def record_signal(index: int, context: StrategyContext, signal: Signal) -> None:
        candle = candles[index]
        next_candle = candles[index + 1]
        open_time = candle.open_time.astimezone(UTC)
        points.append(
            TracePoint(
                candle_open_time=open_time,
                signal_close_time=open_time + interval,
                next_open_time=next_candle.open_time.astimezone(UTC),
                signal=signal,
                indicators=MappingProxyType(dict(context.indicators or {})),
                position=context.position,
            )
        )

    observer: SignalObserver = record_signal
    if on_phase is not None:
        on_phase("compute")
    try:
        simulate(
            list(candles),
            strategy,
            initial_equity=inputs.initial_equity,
            fees_bps=inputs.fees_bps,
            slippage_bps=inputs.slippage_bps,
            on_signal=observer,
            sentiment_source=sentiment_source,
        )
    except TraceUnavailable:
        raise
    except (KeyError, ValueError) as error:
        raise TraceUnavailable(TraceUnavailableReason.INCOMPLETE_HISTORY) from error

    return HistoricalTrace(
        symbol=inputs.symbol,
        timeframe=inputs.timeframe,
        dataset_start=inputs.dataset_start.astimezone(UTC),
        dataset_end=inputs.dataset_end.astimezone(UTC),
        dataset_hash=inputs.dataset_hash,
        points=tuple(points),
    )
