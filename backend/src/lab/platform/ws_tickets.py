"""Short-lived, single-use WebSocket handshake tickets."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from psycopg import AsyncConnection

WS_TICKET_TTL_SECONDS = 30
WS_TICKET_AUDIENCE = "ws"
TICKET_PROTOCOL_PREFIX = "ticket."


def hash_ticket(raw_ticket: str) -> str:
    """Return the SHA-256 hex digest used to store and look up a ticket."""
    return hashlib.sha256(raw_ticket.encode("utf-8")).hexdigest()


def extract_protocol_ticket(header_value: str | None) -> tuple[str | None, str | None]:
    """Extract a `ticket.<opaque>` subprotocol token and an optional negotiated subprotocol."""
    if not header_value:
        return None, None
    protocols = [part.strip() for part in header_value.split(",") if part.strip()]
    ticket: str | None = None
    accepted: str | None = None
    for proto in protocols:
        if proto.startswith(TICKET_PROTOCOL_PREFIX) and len(proto) > len(TICKET_PROTOCOL_PREFIX):
            if ticket is None:
                ticket = proto[len(TICKET_PROTOCOL_PREFIX) :]
            if accepted is None:
                accepted = proto
        elif proto == "lab-v1":
            accepted = "lab-v1"
    return ticket, accepted


async def mint_ticket(
    connection: AsyncConnection,
    owner_id: str,
    *,
    ttl_seconds: int = WS_TICKET_TTL_SECONDS,
    audience: str = WS_TICKET_AUDIENCE,
) -> tuple[str, datetime]:
    """Create and persist a short-lived, single-use WebSocket ticket for `owner_id`."""
    if not owner_id:
        raise ValueError("owner_id is required")
    if ttl_seconds <= 0:
        raise ValueError("ttl_seconds must be positive")
    raw_ticket = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(seconds=ttl_seconds)
    await connection.execute(
        """
        INSERT INTO ws_tickets (ticket_hash, owner_id, audience, expires_at)
        VALUES (%s, %s, %s, %s)
        """,
        (hash_ticket(raw_ticket), owner_id, audience, expires_at),
    )
    return raw_ticket, expires_at


async def consume_ticket(
    connection: AsyncConnection,
    raw_ticket: str,
    *,
    audience: str = WS_TICKET_AUDIENCE,
) -> str | None:
    """Atomically consume a valid, unexpired ticket and return its bound `owner_id`."""
    if not raw_ticket:
        return None
    cursor = await connection.execute(
        """
        UPDATE ws_tickets
        SET consumed_at = now()
        WHERE ticket_hash = %s
          AND audience = %s
          AND consumed_at IS NULL
          AND expires_at > now()
        RETURNING owner_id
        """,
        (hash_ticket(raw_ticket), audience),
    )
    row = await cursor.fetchone()
    return str(row[0]) if row is not None else None
