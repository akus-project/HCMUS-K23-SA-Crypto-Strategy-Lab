"""Durable owner-scoped idempotency receipts and bounded admission budgets."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from uuid import UUID

from psycopg import AsyncConnection

IDEMPOTENCY_KEY_MAX_LEN = 128
RECEIPT_TTL_SECONDS = 86400
MAX_ACTIVE_RUNS_PER_OWNER = 2
MAX_GLOBAL_ACTIVE_RUNS = 8
MAX_SUBMISSIONS_PER_MINUTE = 6
MAX_HISTORY_READS_PER_MINUTE = 60
RATE_WINDOW_SECONDS = 60


class IdempotencyKeyInvalid(ValueError):
    """Raised when an Idempotency-Key header violates length or character bounds."""


class IdempotencyConflict(Exception):
    """Raised when an active idempotency key is reused with a different payload."""


class IdempotencyExpired(Exception):
    """Raised when an idempotency key's receipt has passed its retention TTL."""


class QuotaExceeded(Exception):
    """Raised when a per-owner or global admission/rate budget is exhausted."""

    def __init__(self, detail: str, *, retry_after: int = 1) -> None:
        super().__init__(detail)
        self.detail = detail
        self.retry_after = max(1, retry_after)


def validate_idempotency_key(raw: str | None) -> str | None:
    if raw is None:
        return None
    if not raw or len(raw) > IDEMPOTENCY_KEY_MAX_LEN:
        raise IdempotencyKeyInvalid("Idempotency-Key must be 1 to 128 characters")
    if any(ord(ch) < 0x21 or ord(ch) > 0x7E for ch in raw):
        raise IdempotencyKeyInvalid("Idempotency-Key must contain only printable ASCII")
    return raw


def canonical_request_digest(payload: Mapping[str, object]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class AdmissionRepository:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def check_or_lock_receipt(
        self,
        owner_id: str,
        command: str,
        key: str,
        digest: str,
        *,
        now: datetime | None = None,
    ) -> UUID | None:
        """Serialize same-key admission and return an existing run_id or raise on conflict."""
        current = now or datetime.now(UTC)
        await self._connection.execute(
            "SELECT pg_advisory_xact_lock("
            "hashtextextended(concat_ws('|', %s::text, %s::text, %s::text), 0))",
            (owner_id, command, key),
        )
        cursor = await self._connection.execute(
            """
            SELECT request_digest, run_id, expires_at
            FROM admission_receipts
            WHERE owner_id = %s AND command = %s AND idempotency_key = %s
            """,
            (owner_id, command, key),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        stored_digest, run_id, expires_at = str(row[0]), UUID(str(row[1])), row[2]
        if expires_at <= current:
            raise IdempotencyExpired("idempotency_key_expired")
        if stored_digest != digest:
            raise IdempotencyConflict("idempotency_key_conflict")
        return run_id

    async def record_receipt(
        self,
        owner_id: str,
        command: str,
        key: str,
        digest: str,
        run_id: UUID,
        *,
        response_status: int = 202,
        ttl_seconds: int = RECEIPT_TTL_SECONDS,
        now: datetime | None = None,
    ) -> None:
        current = now or datetime.now(UTC)
        expires_at = current + timedelta(seconds=ttl_seconds)
        await self._connection.execute(
            """
            INSERT INTO admission_receipts (
                owner_id, command, idempotency_key, request_digest,
                run_id, response_status, created_at, expires_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (owner_id, command, key, digest, run_id, response_status, current, expires_at),
        )

    async def enforce_search_budgets(
        self,
        owner_id: str,
        *,
        now: datetime | None = None,
    ) -> None:
        current = now or datetime.now(UTC)
        await self._enforce_rate_bucket(
            owner_id,
            "search_submit",
            limit=MAX_SUBMISSIONS_PER_MINUTE,
            detail="search submission rate limit exceeded",
            now=current,
        )
        cursor = await self._connection.execute(
            """
            SELECT
                count(*) FILTER (WHERE owner_id = %s),
                count(*)
            FROM search_runs
            WHERE state IN ('queued', 'running', 'paused')
            """,
            (owner_id,),
        )
        row = await cursor.fetchone()
        owner_active = int(row[0]) if row else 0
        global_active = int(row[1]) if row else 0
        if owner_active >= MAX_ACTIVE_RUNS_PER_OWNER:
            raise QuotaExceeded("owner active search run quota exceeded", retry_after=10)
        if global_active >= MAX_GLOBAL_ACTIVE_RUNS:
            raise QuotaExceeded("global active search run capacity exhausted", retry_after=10)

    async def enforce_history_rate(
        self,
        owner_id: str,
        *,
        now: datetime | None = None,
    ) -> None:
        await self._enforce_rate_bucket(
            owner_id,
            "history_read",
            limit=MAX_HISTORY_READS_PER_MINUTE,
            detail="history read rate limit exceeded",
            now=now or datetime.now(UTC),
        )

    async def _enforce_rate_bucket(
        self,
        owner_id: str,
        bucket: str,
        *,
        limit: int,
        detail: str,
        now: datetime,
    ) -> None:
        window_start = now - timedelta(seconds=RATE_WINDOW_SECONDS)
        await self._connection.execute(
            "DELETE FROM admission_rate_events WHERE occurred_at < %s",
            (now - timedelta(minutes=5),),
        )
        cursor = await self._connection.execute(
            """
            SELECT count(*), min(occurred_at)
            FROM admission_rate_events
            WHERE owner_id = %s AND bucket = %s AND occurred_at >= %s
            """,
            (owner_id, bucket, window_start),
        )
        row = await cursor.fetchone()
        count = int(row[0]) if row else 0
        oldest = row[1] if row else None
        if count >= limit:
            retry_after = 1
            if oldest is not None:
                remaining = int(
                    (oldest + timedelta(seconds=RATE_WINDOW_SECONDS) - now).total_seconds()
                )
                retry_after = max(1, remaining + 1)
            raise QuotaExceeded(detail, retry_after=retry_after)
        await self._connection.execute(
            "INSERT INTO admission_rate_events (owner_id, bucket, occurred_at) VALUES (%s, %s, %s)",
            (owner_id, bucket, now),
        )
