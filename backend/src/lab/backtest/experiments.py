"""Content-addressed experiment inputs and transactional PostgreSQL results."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from psycopg import AsyncConnection
from psycopg.types.json import Json

from lab.backtest.engine import Simulation, Trade
from lab.backtest.evaluation import Metrics
from lab.market.models import Candle
from lab.strategy.definitions import _freeze, thaw

ENGINE_VERSION = "1"


def source_revision() -> str:
    """Identify the packaged Python sources when a Git checkout is unavailable at runtime."""
    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*.py")):
        digest.update(str(path.relative_to(root)).encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()


def dataset_hash(candles: Sequence[Candle]) -> str:
    if not candles:
        raise ValueError("cannot hash an empty dataset")
    if any(
        candle.open_time.tzinfo is None or candle.open_time.utcoffset() is None
        for candle in candles
    ):
        raise ValueError("candle open_time must be timezone-aware")
    data = [
        (
            candle.symbol,
            candle.timeframe,
            candle.open_time.astimezone(UTC).isoformat(),
            str(candle.open),
            str(candle.high),
            str(candle.low),
            str(candle.close),
            str(candle.volume) if candle.volume is not None else None,
            candle.is_final,
        )
        for candle in candles
    ]
    return hashlib.sha256(json.dumps(data, separators=(",", ":")).encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class ExperimentInput:
    symbol: str
    timeframe: str
    dataset_start: datetime
    dataset_end: datetime
    dataset_hash: str
    strategy_definition_id: UUID
    strategy_version: int
    parameters: Mapping[str, object]
    initial_equity: float
    fees_bps: float
    slippage_bps: float
    seed: int | None
    engine_version: str
    code_revision: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "parameters", _freeze(self.parameters))


class ExperimentRepository:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, inputs: ExperimentInput, result: Simulation, metrics: Metrics) -> UUID:
        if inputs.initial_equity != result.initial_equity:
            raise ValueError("experiment capital does not match simulation")
        experiment_id = uuid4()
        async with self._connection.transaction():
            await self._connection.execute(
                """
                INSERT INTO experiments (
                    id, symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                    strategy_definition_id, strategy_version, combination, fees_bps,
                    slippage_bps, seed, engine_version, code_revision, status, metrics, completed_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'completed', %s, %s
                )
                """,
                (
                    experiment_id,
                    inputs.symbol,
                    inputs.timeframe,
                    inputs.dataset_start,
                    inputs.dataset_end,
                    inputs.dataset_hash,
                    inputs.strategy_definition_id,
                    inputs.strategy_version,
                    Json(
                        {
                            "parameters": thaw(inputs.parameters),
                            "initial_equity": inputs.initial_equity,
                        }
                    ),
                    inputs.fees_bps,
                    inputs.slippage_bps,
                    inputs.seed,
                    inputs.engine_version,
                    inputs.code_revision,
                    Json(asdict(metrics)),
                    datetime.now(UTC),
                ),
            )
            for index, trade in enumerate(result.trades):
                await self._connection.execute(
                    """
                    INSERT INTO trades (
                        experiment_id, seq, side, entry_time, entry_price, exit_time,
                        exit_price, quantity, pnl, fees, exit_reason
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        experiment_id,
                        index,
                        trade.side,
                        trade.entry_time,
                        trade.entry_price,
                        trade.exit_time,
                        trade.exit_price,
                        trade.quantity,
                        trade.pnl,
                        trade.fees,
                        trade.exit_reason,
                    ),
                )
        return experiment_id

    async def get(self, experiment_id: UUID) -> tuple[ExperimentInput, Metrics, tuple[Trade, ...]]:
        cursor = await self._connection.execute(
            """
            SELECT symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                   strategy_definition_id, strategy_version, combination,
                   fees_bps, slippage_bps, seed, engine_version, code_revision, metrics
            FROM experiments WHERE id = %s AND status = 'completed'
            """,
            (experiment_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            raise ValueError(f"experiment {experiment_id} not found")
        config = row[7]
        inputs = ExperimentInput(
            symbol=row[0],
            timeframe=row[1],
            dataset_start=row[2],
            dataset_end=row[3],
            dataset_hash=row[4],
            strategy_definition_id=row[5],
            strategy_version=row[6],
            parameters=config["parameters"],
            initial_equity=config["initial_equity"],
            fees_bps=row[8],
            slippage_bps=row[9],
            seed=row[10],
            engine_version=row[11],
            code_revision=row[12],
        )
        metrics = Metrics(**row[13])
        trades_cursor = await self._connection.execute(
            """
            SELECT side, entry_time, entry_price, exit_time, exit_price,
                   quantity, pnl, fees, exit_reason
            FROM trades WHERE experiment_id = %s ORDER BY seq
            """,
            (experiment_id,),
        )
        trades = tuple(
            Trade(
                record[0],
                record[1],
                float(record[2]),
                record[3],
                float(record[4]),
                float(record[5]),
                float(record[6]),
                float(record[7]),
                record[8],
            )
            for record in await trades_cursor.fetchall()
        )
        return inputs, metrics, trades

    async def list_in_range(
        self,
        *,
        symbol: str | None = None,
        timeframe: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 50,
    ) -> list[dict[str, object]]:
        clauses = ["status = 'completed'"]
        params: list[object] = []
        if symbol is not None:
            clauses.append("symbol = %s")
            params.append(symbol)
        if timeframe is not None:
            clauses.append("timeframe = %s")
            params.append(timeframe)
        if start is not None:
            clauses.append("dataset_start >= %s")
            params.append(start)
        if end is not None:
            clauses.append("dataset_end <= %s")
            params.append(end)
        params.append(limit)
        where_sql = " AND ".join(clauses)
        cursor = await self._connection.execute(
            f"""
            SELECT id, symbol, timeframe, dataset_start, dataset_end,
                   strategy_definition_id, strategy_version, metrics, completed_at
            FROM experiments
            WHERE {where_sql}
            ORDER BY completed_at DESC, id DESC
            LIMIT %s
            """,
            params,
        )
        rows = await cursor.fetchall()
        return [
            {
                "experiment_id": str(row[0]),
                "symbol": row[1],
                "timeframe": row[2],
                "dataset_start": row[3],
                "dataset_end": row[4],
                "strategy_definition_id": str(row[5]),
                "strategy_version": row[6],
                "metrics": row[7],
                "completed_at": row[8],
            }
            for row in rows
        ]
