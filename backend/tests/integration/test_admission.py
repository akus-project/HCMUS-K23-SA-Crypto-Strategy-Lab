from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from psycopg import AsyncConnection

from lab.search.admission import (
    MAX_ACTIVE_RUNS_PER_OWNER,
    MAX_GLOBAL_ACTIVE_RUNS,
    MAX_SUBMISSIONS_PER_MINUTE,
    AdmissionRepository,
    IdempotencyConflict,
    IdempotencyExpired,
    QuotaExceeded,
    canonical_request_digest,
)
from lab.search.queue import PostgresJobQueue

pytestmark = pytest.mark.no_auto_auth


@pytest.mark.asyncio
async def test_concurrent_same_key_and_conflict_and_expiry() -> None:
    owner_a = f"oidc:alice-{uuid4()}"
    owner_b = f"oidc:bob-{uuid4()}"
    key = f"key-{uuid4()}"
    digest_1 = canonical_request_digest({"symbol": "BTCUSDT", "seed": 1})
    digest_2 = canonical_request_digest({"symbol": "BTCUSDT", "seed": 2})

    async def submit_once(owner: str, digest: str):
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as conn:
            async with conn.transaction():
                admission = AdmissionRepository(conn)
                existing = await admission.check_or_lock_receipt(
                    owner, "create_search_run", key, digest
                )
                if existing is not None:
                    return existing, False
                run_id = uuid4()
                queue = PostgresJobQueue(conn)
                await queue.create_run(
                    run_id=run_id,
                    seed=1,
                    inputs={},
                    limits={"max_candidates": 1},
                    owner_id=owner,
                )
                await queue.enqueue(run_id, "search_step", {})
                await admission.record_receipt(owner, "create_search_run", key, digest, run_id)
                return run_id, True

    first_res, second_res = await asyncio.gather(
        submit_once(owner_a, digest_1),
        submit_once(owner_a, digest_1),
    )
    assert first_res[0] == second_res[0]
    assert [first_res[1], second_res[1]].count(True) == 1

    # Different owner's key space is independent
    bob_run_id, bob_created = await submit_once(owner_b, digest_1)
    assert bob_created is True
    assert bob_run_id != first_res[0]

    # Changed payload conflicts; failed commit leaves no receipt
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        admission = AdmissionRepository(conn)
        with pytest.raises(IdempotencyConflict):
            async with conn.transaction():
                await admission.check_or_lock_receipt(owner_a, "create_search_run", key, digest_2)

        # Simulate failed commit before commit -> no receipt, retry succeeds
        rollback_key = f"rb-{uuid4()}"
        with pytest.raises(RuntimeError):
            async with conn.transaction():
                assert (
                    await admission.check_or_lock_receipt(
                        owner_a, "create_search_run", rollback_key, digest_1
                    )
                    is None
                )
                rb_run = uuid4()
                await PostgresJobQueue(conn).create_run(
                    run_id=rb_run,
                    seed=1,
                    inputs={},
                    limits={"max_candidates": 1},
                    owner_id=owner_a,
                )
                await admission.record_receipt(
                    owner_a, "create_search_run", rollback_key, digest_1, rb_run
                )
                raise RuntimeError("simulated failure before commit")

        async with conn.transaction():
            assert (
                await admission.check_or_lock_receipt(
                    owner_a, "create_search_run", rollback_key, digest_1
                )
                is None
            )

        # Expired receipt raises IdempotencyExpired and does not rebind
        await conn.execute(
            "UPDATE admission_receipts SET expires_at = now() - interval '1 second' "
            "WHERE owner_id = %s AND idempotency_key = %s",
            (owner_a, key),
        )
        with pytest.raises(IdempotencyExpired):
            async with conn.transaction():
                await admission.check_or_lock_receipt(owner_a, "create_search_run", key, digest_1)


@pytest.mark.asyncio
async def test_per_owner_and_global_quotas_and_rate_limits() -> None:
    owner = f"oidc:quota-{uuid4()}"
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        admission = AdmissionRepository(conn)
        queue = PostgresJobQueue(conn)

        # Clear any unrelated active runs from prior tests
        await conn.execute(
            "UPDATE search_runs SET state = 'completed' "
            "WHERE state IN ('queued', 'running', 'paused')"
        )

        for _ in range(MAX_ACTIVE_RUNS_PER_OWNER):
            await admission.enforce_search_budgets(owner)
            await queue.create_run(
                run_id=uuid4(),
                seed=1,
                inputs={},
                limits={"max_candidates": 1},
                owner_id=owner,
            )

        with pytest.raises(QuotaExceeded) as exc:
            await admission.enforce_search_budgets(owner)
        assert exc.value.retry_after >= 1

        # Global cap across distinct owners
        other_owners = [f"oidc:other-{uuid4()}" for _ in range(MAX_GLOBAL_ACTIVE_RUNS)]
        for idx in range(MAX_GLOBAL_ACTIVE_RUNS - MAX_ACTIVE_RUNS_PER_OWNER):
            await admission.enforce_search_budgets(other_owners[idx])
            await queue.create_run(
                run_id=uuid4(),
                seed=1,
                inputs={},
                limits={"max_candidates": 1},
                owner_id=other_owners[idx],
            )
        with pytest.raises(QuotaExceeded):
            await admission.enforce_search_budgets(other_owners[-1])

        # Submission rate limit (6/min)
        rate_owner = f"oidc:rate-{uuid4()}"
        now = datetime.now(UTC)
        for _ in range(MAX_SUBMISSIONS_PER_MINUTE):
            await admission._enforce_rate_bucket(
                rate_owner,
                "search_submit",
                limit=MAX_SUBMISSIONS_PER_MINUTE,
                detail="rate",
                now=now,
            )
        with pytest.raises(QuotaExceeded) as rate_exc:
            await admission._enforce_rate_bucket(
                rate_owner,
                "search_submit",
                limit=MAX_SUBMISSIONS_PER_MINUTE,
                detail="rate",
                now=now + timedelta(seconds=5),
            )
        assert rate_exc.value.retry_after >= 1


@pytest.mark.asyncio
async def test_fair_ready_owner_dispatch_prevents_noisy_owner_starvation() -> None:
    noisy = f"oidc:noisy-{uuid4()}"
    quiet = f"oidc:quiet-{uuid4()}"
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        await conn.execute(
            "UPDATE search_runs SET state = 'completed' "
            "WHERE state IN ('queued', 'running', 'paused')"
        )
        queue = PostgresJobQueue(conn)
        noisy_run = uuid4()
        quiet_run = uuid4()
        await queue.create_run(
            run_id=noisy_run, seed=1, inputs={}, limits={"max_candidates": 4}, owner_id=noisy
        )
        await queue.create_run(
            run_id=quiet_run, seed=2, inputs={}, limits={"max_candidates": 1}, owner_id=quiet
        )
        await conn.execute(
            "UPDATE search_runs SET state = 'running' WHERE id IN (%s, %s)",
            (noisy_run, quiet_run),
        )
        for idx in range(4):
            await queue.enqueue(noisy_run, "candidate_evaluation", {}, candidate_index=idx)
        await queue.enqueue(quiet_run, "candidate_evaluation", {}, candidate_index=0)

        try:
            first = await queue.claim_next("worker-1")
            second = await queue.claim_next("worker-2")
            assert first is not None and second is not None
            assert {first.run_id, second.run_id} == {noisy_run, quiet_run}
        finally:
            async with await AsyncConnection.connect(
                os.environ["MIGRATION_DATABASE_URL"], autocommit=True
            ) as admin_conn:
                await admin_conn.execute(
                    "DELETE FROM search_runs WHERE id IN (%s, %s)",
                    (noisy_run, quiet_run),
                )
            await conn.execute(
                "UPDATE owner_dispatch_state SET last_dispatched_at = now() "
                "WHERE owner_id IN (%s, %s)",
                (noisy, quiet),
            )
