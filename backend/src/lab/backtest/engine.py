"""Deterministic close-signal, next-open execution with one simulated position."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite

from lab.backtest.indicators import indicator_snapshots
from lab.market.history import select_complete_range
from lab.market.models import Candle
from lab.market.scope import TIMEFRAME_MINUTES, validate_market_request
from lab.strategy.domain import (
    MarketCandle,
    SentimentInput,
    Signal,
    Strategy,
    StrategyContext,
    _CandleHistoryView,
)

SignalObserver = Callable[[int, StrategyContext, Signal], None]
SentimentSource = Callable[[datetime], SentimentInput]


@dataclass(frozen=True, slots=True)
class Trade:
    side: str
    entry_time: datetime
    entry_price: float
    exit_time: datetime
    exit_price: float
    quantity: float
    pnl: float
    fees: float
    exit_reason: str


@dataclass(frozen=True, slots=True)
class Simulation:
    trades: tuple[Trade, ...]
    equity: tuple[float, ...]
    initial_equity: float
    sentiment_inputs: tuple[SentimentInput, ...] = ()


@dataclass(slots=True)
class _Position:
    side: str
    entry_time: datetime
    entry_price: float
    quantity: float
    equity_before: float
    entry_fee: float


def simulate(
    candles: list[Candle],
    strategy: Strategy,
    *,
    initial_equity: float,
    fees_bps: float,
    slippage_bps: float,
    on_signal: SignalObserver | None = None,
    sentiment_source: SentimentSource | None = None,
) -> Simulation:
    if len(candles) < 2:
        raise ValueError("backtest requires at least two candles")
    if not isfinite(initial_equity) or initial_equity <= 0:
        raise ValueError("initial equity must be finite and positive")
    if not isfinite(fees_bps) or fees_bps < 0:
        raise ValueError("fees must be finite and nonnegative")
    if not isfinite(slippage_bps) or not 0 <= slippage_bps < 10000:
        raise ValueError("slippage must be finite and between zero and 10000 bps")
    first = candles[0]
    validate_market_request(first.symbol, first.timeframe, first.open_time, candles[-1].open_time)
    if any(c.symbol != first.symbol or c.timeframe != first.timeframe for c in candles):
        raise ValueError("backtest candles must have the same market context")
    if any(
        not c.is_final
        or not all(
            isfinite(float(value)) and float(value) > 0
            for value in (c.open, c.high, c.low, c.close)
        )
        for c in candles
    ):
        raise ValueError("backtest requires finite positive final candles")
    if list(candles) != select_complete_range(
        candles, first.timeframe, first.open_time, candles[-1].open_time
    ):
        raise ValueError("backtest candles must be ordered")

    fees = fees_bps / 10000
    slip = slippage_bps / 10000
    realized = initial_equity
    position: _Position | None = None
    pending = Signal.HOLD
    trades: list[Trade] = []
    equity_curve: list[float] = []
    context_candles: list[MarketCandle] = []
    sentiment_inputs: list[SentimentInput] = []
    indicators = indicator_snapshots(candles, strategy)

    def close(price: float, when: datetime, reason: str) -> None:
        nonlocal position, realized
        assert position is not None
        exit_price = price * (1 - slip if position.side == "long" else 1 + slip)
        exit_fee = exit_price * position.quantity * fees
        gross = (exit_price - position.entry_price) * position.quantity
        if position.side == "short":
            gross = -gross
        pnl = gross - position.entry_fee - exit_fee
        trades.append(
            Trade(
                position.side,
                position.entry_time,
                position.entry_price,
                when,
                exit_price,
                position.quantity,
                pnl,
                position.entry_fee + exit_fee,
                reason,
            )
        )
        realized = position.equity_before + pnl
        position = None

    for index, candle in enumerate(candles):
        if pending is not Signal.HOLD:
            side = "long" if pending is Signal.BUY else "short"
            if position is not None and position.side != side:
                close(float(candle.open), candle.open_time, "reversal")
            if position is None:
                entry_price = float(candle.open) * (1 + slip if side == "long" else 1 - slip)
                quantity = realized / entry_price
                position = _Position(
                    side,
                    candle.open_time,
                    entry_price,
                    quantity,
                    realized,
                    quantity * entry_price * fees,
                )
        context_candles.append(
            MarketCandle(float(candle.high), float(candle.low), float(candle.close))
        )
        if index == len(candles) - 1 and position is not None:
            close(
                float(candle.close),
                candle.open_time + timedelta(minutes=TIMEFRAME_MINUTES[candle.timeframe]),
                "end_of_data",
            )
        equity_at_close = realized
        if position is not None:
            movement = (float(candle.close) - position.entry_price) * position.quantity
            equity_at_close = (
                position.equity_before
                - position.entry_fee
                + (movement if position.side == "long" else -movement)
            )
        equity_curve.append(equity_at_close)
        if index < len(candles) - 1:
            sentiment_input = None
            if sentiment_source is not None:
                decision_time = candle.open_time + timedelta(
                    minutes=TIMEFRAME_MINUTES[candle.timeframe]
                )
                sentiment_input = sentiment_source(decision_time)
                if not isinstance(sentiment_input, SentimentInput):
                    raise ValueError("sentiment source must produce a SentimentInput")
                sentiment_inputs.append(sentiment_input)
            context = StrategyContext(
                first.symbol,
                first.timeframe,
                _CandleHistoryView(context_candles, len(context_candles)),
                indicators=indicators[index],
                sentiment=(
                    sentiment_input.score
                    if sentiment_input is not None and sentiment_input.available
                    else None
                ),
                sentiment_input=sentiment_input,
                position=position.side if position is not None else None,
            )
            pending = strategy.analyze(context)
            if not isinstance(pending, Signal):
                raise ValueError("strategy must produce a valid signal")
            if on_signal is not None:
                on_signal(index, context, pending)
    return Simulation(tuple(trades), tuple(equity_curve), initial_equity, tuple(sentiment_inputs))
