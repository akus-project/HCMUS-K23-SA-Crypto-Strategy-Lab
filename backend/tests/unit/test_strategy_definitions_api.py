from __future__ import annotations

from collections.abc import Iterator
from contextlib import asynccontextmanager
from uuid import UUID

import httpx
import pytest

import lab.api as api_module
from lab.api import app
from lab.strategy.definitions import StrategyDefinition


class _FakeConnection:
    async def __aenter__(self) -> _FakeConnection:
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    def transaction(self) -> _FakeConnection:
        return self


class _MemoryStrategyRepository:
    def __init__(self, store: list[tuple[str, StrategyDefinition]]) -> None:
        self._store = store

    async def add(self, definition: StrategyDefinition, *, owner_id: str) -> None:
        self._store.append((owner_id, definition))

    async def list_all(self, *, owner_id: str, limit: int = 200) -> list[StrategyDefinition]:
        return sorted(
            [item for owner, item in self._store if owner == owner_id],
            key=lambda item: (item.name, -item.version, str(item.strategy_id)),
        )[:limit]

    async def next_version(self, strategy_id: UUID, *, owner_id: str) -> int:
        versions = [
            item.version
            for owner, item in self._store
            if owner == owner_id and item.strategy_id == strategy_id
        ]
        if not versions:
            raise KeyError("strategy definition not found")
        return max(versions) + 1


@pytest.fixture
def memory_strategy_store(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[list[tuple[str, StrategyDefinition]]]:
    store: list[tuple[str, StrategyDefinition]] = []

    async def fake_connect(*_args: object, **_kwargs: object) -> _FakeConnection:
        return _FakeConnection()

    @asynccontextmanager
    async def fake_async_connect(*_args: object, **_kwargs: object):
        yield _FakeConnection()

    monkeypatch.setenv("DATABASE_URL", "postgresql://lab_app:test@127.0.0.1:5432/test")
    monkeypatch.setattr(api_module.AsyncConnection, "connect", staticmethod(fake_connect))
    monkeypatch.setattr(
        api_module,
        "StrategyDefinitionRepository",
        lambda _conn: _MemoryStrategyRepository(store),
    )
    yield store


@pytest.mark.asyncio
async def test_strategy_definitions_unavailable_without_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/strategy-definitions")
    assert response.status_code == 503
    assert response.json() == {"detail": "strategy service unavailable"}


@pytest.mark.asyncio
async def test_create_strategy_definition_rejects_unknown_type(
    memory_strategy_store: list[tuple[str, StrategyDefinition]],
) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/strategy-definitions",
            json={
                "strategy_type": "unknown_strategy",
                "name": "Bad Strategy",
                "parameters": {},
            },
        )
    assert response.status_code == 400
    assert "unknown strategy type" in response.json()["detail"]
    assert memory_strategy_store == []


@pytest.mark.asyncio
async def test_create_strategy_definition_rejects_invalid_parameters(
    memory_strategy_store: list[tuple[str, StrategyDefinition]],
) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/strategy-definitions",
            json={
                "strategy_type": "moving_average",
                "name": "Bad MA",
                "parameters": {"fast_window": 30, "slow_window": 10},
            },
        )
    assert response.status_code == 400
    assert memory_strategy_store == []


@pytest.mark.asyncio
async def test_create_and_list_strategy_definitions(
    memory_strategy_store: list[tuple[str, StrategyDefinition]],
) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        created = await client.post(
            "/api/strategy-definitions",
            json={
                "strategy_type": "moving_average",
                "name": "MA 9/21",
                "parameters": {"fast_window": 9, "slow_window": 21},
            },
        )
        assert created.status_code == 201
        body = created.json()
        assert body["version"] == 1
        assert body["strategy_type"] == "moving_average"
        assert body["name"] == "MA 9/21"
        assert body["category"] == "technical"
        assert body["parameters"] == {"fast_window": 9, "slow_window": 21}

        listed = await client.get("/api/strategy-definitions")
        assert listed.status_code == 200
        assert len(listed.json()["definitions"]) == 1
        assert listed.json()["definitions"][0]["strategy_id"] == body["strategy_id"]
