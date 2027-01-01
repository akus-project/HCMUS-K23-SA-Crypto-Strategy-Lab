import asyncio

import pytest
from tests.unit.test_market_websocket import Connection

from lab.platform.market_websocket import (
    MAX_WS_CONNECTIONS_PER_OWNER,
    MarketHub,
)
from lab.search.admission import (
    IdempotencyKeyInvalid,
    canonical_request_digest,
    validate_idempotency_key,
)


def test_validate_idempotency_key_bounds() -> None:
    assert validate_idempotency_key(None) is None
    assert validate_idempotency_key("req-123_abc") == "req-123_abc"
    with pytest.raises(IdempotencyKeyInvalid):
        validate_idempotency_key("")
    with pytest.raises(IdempotencyKeyInvalid):
        validate_idempotency_key("a" * 129)
    with pytest.raises(IdempotencyKeyInvalid):
        validate_idempotency_key("bad key with spaces")


def test_canonical_request_digest_is_order_independent() -> None:
    first = canonical_request_digest({"b": 2, "a": {"y": 1, "x": 0}})
    second = canonical_request_digest({"a": {"x": 0, "y": 1}, "b": 2})
    third = canonical_request_digest({"a": {"x": 0, "y": 2}, "b": 2})
    assert first == second
    assert first != third


@pytest.mark.asyncio
async def test_market_hub_enforces_per_owner_websocket_limit() -> None:
    hub = MarketHub()
    accepted = [Connection() for _ in range(MAX_WS_CONNECTIONS_PER_OWNER)]
    rejected = Connection()

    async with asyncio.timeout(2), asyncio.TaskGroup() as tasks:
        for conn in accepted:
            tasks.create_task(hub.serve(conn.socket, owner_id="oidc:alice"))
            assert (await conn.outbox.get())["type"] == "websocket.accept"

        tasks.create_task(hub.serve(rejected.socket, owner_id="oidc:alice"))
        close = await rejected.outbox.get()
        assert close["type"] == "websocket.close"
        assert close["code"] == 1013

        other = Connection()
        tasks.create_task(hub.serve(other.socket, owner_id="oidc:bob"))
        assert (await other.outbox.get())["type"] == "websocket.accept"

        for conn in accepted:
            await conn.disconnect()
        await other.disconnect()
