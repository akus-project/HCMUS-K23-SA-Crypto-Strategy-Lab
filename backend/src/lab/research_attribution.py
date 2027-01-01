"""Restricted offline attribution of a complete, inactive legacy search graph."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from uuid import UUID, uuid4

from psycopg import AsyncConnection, sql
from psycopg.types.json import Json

LEGACY = "legacy:quarantine"


def _references(data: Mapping[str, object]) -> set[tuple[UUID, int]]:
    versions = data.get("strategy_versions", [])
    if not isinstance(versions, list):
        raise ValueError("ambiguous research graph")
    references: set[tuple[UUID, int]] = set()
    for item in versions:
        if not isinstance(item, dict):
            raise ValueError("ambiguous research graph")
        try:
            references.add((UUID(str(item["strategy_id"])), int(item["version"])))
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("ambiguous research graph") from error
    return references


async def _graph_evidence(
    connection: AsyncConnection,
    run_id: UUID,
    experiment_ids: list[UUID],
    definition_ids: list[UUID],
) -> tuple[str, dict[str, int]]:
    rows: dict[str, list[object]] = {}
    for table, predicate, values in (
        ("search_runs", "id = %s", (run_id,)),
        ("jobs", "run_id = %s", (run_id,)),
        ("result_outbox", "run_id = %s", (run_id,)),
        ("strategy_definitions", "strategy_id = ANY(%s)", (definition_ids,)),
        ("experiments", "id = ANY(%s)", (experiment_ids,)),
        ("trades", "experiment_id = ANY(%s)", (experiment_ids,)),
        ("trace_jobs", "experiment_id = ANY(%s)", (experiment_ids,)),
        ("trace_artifacts", "experiment_id = ANY(%s)", (experiment_ids,)),
        (
            "trace_point_pages",
            "artifact_id IN (SELECT id FROM trace_artifacts WHERE experiment_id = ANY(%s))",
            (experiment_ids,),
        ),
    ):
        cursor = await connection.execute(
            sql.SQL(
                "SELECT to_jsonb(t) - 'owner_id' FROM {} AS t "
                "WHERE {} ORDER BY (to_jsonb(t) - 'owner_id')::text"
            ).format(sql.Identifier(table), sql.SQL(predicate)),
            values,
        )
        rows[table] = [row[0] for row in await cursor.fetchall()]
    digest = hashlib.sha256(
        json.dumps(rows, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()
    return digest, {table: len(records) for table, records in rows.items()}


async def attribute_legacy_run(
    connection: AsyncConnection,
    *,
    run_id: UUID,
    owner_id: str,
    actor: str,
    reason: str,
) -> UUID:
    """Claim a terminal graph with the migration role; never call from an HTTP route."""
    if not owner_id.startswith("oidc:") or len(owner_id) > 128:
        raise ValueError("target must be a verified synthetic OIDC principal")
    if not actor.strip() or len(actor) > 128 or not reason.strip():
        raise ValueError("identified actor and reason are required")
    role = await (await connection.execute("SELECT current_user")).fetchone()
    if role is None or role[0] != "lab_migrator":
        raise PermissionError("operator migration role required")

    async with connection.transaction():
        await connection.execute("SET LOCAL lock_timeout = '2s'")
        await connection.execute("SET LOCAL statement_timeout = '10s'")
        await connection.execute(
            "LOCK TABLE strategy_definitions, search_runs, jobs, experiments, "
            "result_outbox, trace_jobs IN SHARE ROW EXCLUSIVE MODE"
        )
        await connection.execute("SET CONSTRAINTS ALL DEFERRED")
        run = await (
            await connection.execute(
                "SELECT owner_id, state, inputs FROM search_runs WHERE id = %s FOR UPDATE",
                (run_id,),
            )
        ).fetchone()
        if run is None or run[0] != LEGACY:
            raise ValueError("legacy graph not found or already attributed")
        if run[1] not in ("completed", "failed"):
            raise ValueError("active research graph cannot be attributed")
        job_rows = await (
            await connection.execute(
                "SELECT id, state, payload, outcome FROM jobs WHERE run_id = %s FOR UPDATE",
                (run_id,),
            )
        ).fetchall()
        if any(job[1] in ("queued", "running") for job in job_rows):
            raise ValueError("active research graph cannot be attributed")
        outbox_rows = await (
            await connection.execute(
                "SELECT event_id, experiment_id FROM result_outbox WHERE run_id = %s FOR UPDATE",
                (run_id,),
            )
        ).fetchall()
        experiment_ids = {row[1] for row in outbox_rows}
        active_trace = await (
            await connection.execute(
                "SELECT 1 FROM trace_jobs WHERE experiment_id = ANY(%s) "
                "AND state IN ('queued', 'running') LIMIT 1",
                (list(experiment_ids),),
            )
        ).fetchone()
        if active_trace is not None:
            raise ValueError("active trace graph cannot be attributed")
        experiment_rows = await (
            await connection.execute(
                """
                SELECT id, owner_id, strategy_definition_id, strategy_version,
                       dataset_hash, combination
                FROM experiments
                WHERE id = ANY(%s) FOR UPDATE
                """,
                (list(experiment_ids),),
            )
        ).fetchall()
        if len(experiment_rows) != len(experiment_ids) or any(
            row[1] != LEGACY for row in experiment_rows
        ):
            raise ValueError("incomplete or mixed-owner research graph")

        definitions = _references(run[2])
        definitions.update((row[2], row[3]) for row in experiment_rows)
        for job in job_rows:
            outcome = job[3] or (job[2].get("outcome") if isinstance(job[2], dict) else None)
            if isinstance(outcome, dict):
                result_id = outcome.get("experiment_id")
                if result_id is not None and UUID(str(result_id)) not in experiment_ids:
                    raise ValueError("partial research graph")
            members = job[2].get("members", []) if isinstance(job[2], dict) else []
            if isinstance(members, list):
                definitions.update(_references({"strategy_versions": members}))
            else:
                raise ValueError("ambiguous research graph")

        definition_rows = await (
            await connection.execute(
                """
                SELECT strategy_id, version, owner_id FROM strategy_definitions
                WHERE (strategy_id, version) IN (
                    SELECT e.strategy_definition_id, e.strategy_version
                    FROM experiments AS e WHERE e.id = ANY(%s)
                ) OR strategy_id = ANY(%s)
                FOR UPDATE
                """,
                (list(experiment_ids), [key[0] for key in definitions]),
            )
        ).fetchall()
        actual = {(row[0], row[1]) for row in definition_rows}
        if actual != definitions or any(row[2] != LEGACY for row in definition_rows):
            raise ValueError("incomplete or mixed-owner research graph")

        other_experiments = await (
            await connection.execute(
                "SELECT strategy_definition_id, strategy_version FROM experiments "
                "WHERE id <> ALL(%s)",
                (list(experiment_ids),),
            )
        ).fetchall()
        if definitions.intersection(other_experiments):
            raise ValueError("shared strategy definition")
        all_definitions = await (
            await connection.execute(
                "SELECT strategy_id, version, parameters FROM strategy_definitions"
            )
        ).fetchall()
        for strategy_id, version, parameters in all_definitions:
            children = _references({"strategy_versions": parameters.get("children", [])})
            if (strategy_id, version) in definitions:
                if not children.issubset(definitions):
                    raise ValueError("partial composite research graph")
            elif definitions.intersection(children):
                raise ValueError("shared strategy definition")
        other_outbox = await (
            await connection.execute(
                "SELECT 1 FROM result_outbox WHERE experiment_id = ANY(%s) "
                "AND run_id <> %s LIMIT 1",
                (list(experiment_ids), run_id),
            )
        ).fetchone()
        if other_outbox is not None:
            raise ValueError("shared result graph")
        other_runs = await (
            await connection.execute("SELECT inputs FROM search_runs WHERE id <> %s", (run_id,))
        ).fetchall()
        if any(definitions.intersection(_references(row[0])) for row in other_runs):
            raise ValueError("shared strategy definition")
        other_jobs = await (
            await connection.execute("SELECT payload FROM jobs WHERE run_id <> %s", (run_id,))
        ).fetchall()
        for row in other_jobs:
            members = row[0].get("members", []) if isinstance(row[0], dict) else []
            if not isinstance(members, list):
                raise ValueError("ambiguous research graph")
            if definitions.intersection(_references({"strategy_versions": members})):
                raise ValueError("shared strategy definition")

        before, counts = await _graph_evidence(
            connection, run_id, list(experiment_ids), [key[0] for key in definitions]
        )
        for key in sorted(definitions, key=lambda value: (str(value[0]), value[1])):
            await connection.execute(
                "UPDATE strategy_definitions SET owner_id = %s "
                "WHERE strategy_id = %s AND version = %s AND owner_id = %s",
                (owner_id, key[0], key[1], LEGACY),
            )
        await connection.execute(
            "UPDATE search_runs SET owner_id = %s WHERE id = %s AND owner_id = %s",
            (owner_id, run_id, LEGACY),
        )
        await connection.execute(
            "UPDATE jobs SET owner_id = %s WHERE run_id = %s AND owner_id = %s",
            (owner_id, run_id, LEGACY),
        )
        await connection.execute(
            "UPDATE experiments SET owner_id = %s WHERE id = ANY(%s) AND owner_id = %s",
            (owner_id, list(experiment_ids), LEGACY),
        )
        await connection.execute(
            """
            INSERT INTO context_revisions (
                owner_id, symbol, timeframe, dataset_start, dataset_end, source_revision
            )
            SELECT %s, symbol, timeframe, dataset_start, dataset_end, max(source_revision)
            FROM result_outbox
            WHERE run_id = %s AND owner_id = %s
            GROUP BY symbol, timeframe, dataset_start, dataset_end
            ON CONFLICT (owner_id, symbol, timeframe, dataset_start, dataset_end)
            DO UPDATE SET source_revision = GREATEST(
                context_revisions.source_revision, EXCLUDED.source_revision
            )
            """,
            (owner_id, run_id, LEGACY),
        )
        await connection.execute(
            "UPDATE result_outbox SET owner_id = %s WHERE run_id = %s AND owner_id = %s",
            (owner_id, run_id, LEGACY),
        )
        await connection.execute(
            "UPDATE leaderboard_entries SET owner_id = %s "
            "WHERE experiment_id = ANY(%s) AND owner_id = %s",
            (owner_id, list(experiment_ids), LEGACY),
        )
        await connection.execute(
            "UPDATE shadow_leaderboard_entries SET owner_id = %s "
            "WHERE experiment_id = ANY(%s) AND owner_id = %s",
            (owner_id, list(experiment_ids), LEGACY),
        )
        after, after_counts = await _graph_evidence(
            connection, run_id, list(experiment_ids), [key[0] for key in definitions]
        )
        if before != after or counts != after_counts:
            raise ValueError("immutable research evidence changed during attribution")
        audit_id = uuid4()
        await connection.execute(
            """
            INSERT INTO research_attribution_audit
                (id, run_id, actor, reason, old_owner_id, new_owner_id, evidence)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                audit_id,
                run_id,
                actor.strip(),
                reason.strip(),
                LEGACY,
                owner_id,
                Json(
                    {
                        "job_count": len(job_rows),
                        "experiment_count": len(experiment_rows),
                        "outbox_count": len(outbox_rows),
                        "definition_count": len(definitions),
                        "before_sha256": before,
                        "after_sha256": after,
                        "row_counts": counts,
                    }
                ),
            ),
        )
        return audit_id
