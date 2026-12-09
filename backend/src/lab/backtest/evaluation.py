"""Strategy-independent evaluation of closed trades and mark-to-market equity."""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from statistics import fmean, pstdev

from lab.backtest.engine import Simulation
from lab.market.scope import TIMEFRAME_MINUTES


@dataclass(frozen=True, slots=True)
class Metrics:
    total_return: float
    net_pnl: float
    win_rate: float
    max_drawdown: float
    trade_count: int
    profit_factor: float | None
    sharpe_ratio: float | None


def evaluate(simulation: Simulation, *, timeframe: str) -> Metrics:
    if timeframe not in TIMEFRAME_MINUTES:
        raise ValueError(f"unsupported timeframe: {timeframe}")
    trades = simulation.trades
    if not trades:
        return Metrics(0.0, 0.0, 0.0, 0.0, 0, None, None)
    profits = [trade.pnl for trade in trades]
    gross_profit = sum(profit for profit in profits if profit > 0)
    gross_loss = -sum(profit for profit in profits if profit < 0)
    peak = simulation.initial_equity
    drawdown = 0.0
    prior = simulation.initial_equity
    returns: list[float] = []
    for current in simulation.equity:
        returns.append(current / prior - 1 if prior > 0 else 0.0)
        peak = max(peak, current)
        drawdown = max(drawdown, (peak - current) / peak)
        prior = current
    deviation = pstdev(returns)
    sharpe = (
        fmean(returns) / deviation * sqrt(365 * 24 * 60 / TIMEFRAME_MINUTES[timeframe])
        if deviation > 0
        else None
    )
    return Metrics(
        total_return=simulation.equity[-1] / simulation.initial_equity - 1,
        net_pnl=sum(profits),
        win_rate=sum(profit > 0 for profit in profits) / len(trades),
        max_drawdown=drawdown,
        trade_count=len(trades),
        profit_factor=gross_profit / gross_loss if gross_loss else None,
        sharpe_ratio=sharpe,
    )
