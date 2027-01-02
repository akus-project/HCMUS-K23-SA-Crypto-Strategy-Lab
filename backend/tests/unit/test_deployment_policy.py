"""Fail-closed public multi-user deployment policy tests."""

from __future__ import annotations

import pytest

from lab.deployment_policy import evaluate_deployment_policy, normalize_origin


def public_environment() -> dict[str, str]:
    return {
        "LAB_PUBLIC_MULTI_USER": "1",
        "LAB_DEPLOYED": "1",
        "LAB_AUTH_MODE": "oidc",
        "LAB_OIDC_ISSUER": "https://issuer.example.test",
        "LAB_OIDC_AUDIENCE": "research-api",
        "LAB_OIDC_JWKS_URL": "https://issuer.example.test/jwks",
        "LAB_OIDC_REQUIRED_SCOPE": "research:access",
        "LAB_EDGE_TLS": "1",
        "LAB_APPROVED_ORIGINS": "https://app.example.test,https://admin.example.test:8443",
        "LAB_CROSS_ZONE_TLS": "1",
        "LAB_DATABASE_PRIVATE": "1",
        "LAB_WORKLOAD_ROLE": "api",
        "DATABASE_URL": (
            "postgresql://lab_api:database-secret@db.internal:5432/crypto_strategy_lab"
            "?sslmode=verify-full"
        ),
    }


def configure(monkeypatch: pytest.MonkeyPatch, **values: str) -> None:
    for key in (
        "LAB_PUBLIC_MULTI_USER",
        "LAB_DEPLOYED",
        "LAB_EDGE_TLS",
        "LAB_APPROVED_ORIGINS",
        "LAB_CROSS_ZONE_TLS",
        "LAB_DATABASE_PRIVATE",
        "LAB_DB_PRIVATE",
        "LAB_BROKER_PRIVATE",
        "LAB_REDIS_PRIVATE",
        "LAB_MODEL_PRIVATE",
        "LAB_WORKLOAD_ROLE",
        "DATABASE_URL",
        "DATABASE_URL_FILE",
        "REDIS_URL",
        "MODEL_SERVICE_URL",
    ):
        monkeypatch.delenv(key, raising=False)
    for key, value in {**public_environment(), **values}.items():
        if value:
            monkeypatch.setenv(key, value)
        else:
            monkeypatch.delenv(key, raising=False)


def test_default_local_mode_keeps_public_gate_disabled_and_local_demo_allowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure(monkeypatch, LAB_PUBLIC_MULTI_USER="")

    decision = evaluate_deployment_policy(expected_role="api")

    assert decision.public_multi_user_requested is False
    assert decision.public_multi_user_allowed is False
    assert decision.local_demo_allowed is True
    assert decision.denied_reasons == ()


def test_complete_private_tls_configuration_enables_public_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure(monkeypatch)

    decision = evaluate_deployment_policy(expected_role="api")

    assert decision.public_multi_user_allowed is True
    assert decision.denied_reasons == ()
    assert decision.approved_origins == (
        "https://app.example.test",
        "https://admin.example.test:8443",
    )


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"LAB_EDGE_TLS": ""}, "edge_tls_missing"),
        ({"LAB_CROSS_ZONE_TLS": ""}, "cross_zone_tls_missing"),
        ({"LAB_APPROVED_ORIGINS": ""}, "approved_origins_invalid"),
        ({"LAB_APPROVED_ORIGINS": "http://app.example.test"}, "approved_origins_invalid"),
        ({"LAB_APPROVED_ORIGINS": "https://*.example.test"}, "approved_origins_invalid"),
        ({"LAB_DATABASE_PRIVATE": ""}, "database_private_endpoint_missing"),
        (
            {
                "DATABASE_URL": (
                    "postgresql://lab_api:secret@db.example.com:5432/crypto_strategy_lab"
                    "?sslmode=require"
                )
            },
            "database_public_endpoint",
        ),
        (
            {
                "DATABASE_URL": (
                    "postgresql://lab_api:secret@db.internal:5432/crypto_strategy_lab"
                )
            },
            "database_tls_missing",
        ),
        (
            {
                "DATABASE_URL": (
                    "postgresql://lab_api:secret@db.internal:5432/crypto_strategy_lab"
                    "?sslmode=disable"
                )
            },
            "database_tls_missing",
        ),
        ({"LAB_WORKLOAD_ROLE": ""}, "workload_role_missing"),
        ({"LAB_WORKLOAD_ROLE": "projector"}, "workload_role_mismatch"),
        (
            {
                "DATABASE_URL": (
                    "postgresql://lab_app:secret@db.internal:5432/crypto_strategy_lab"
                    "?sslmode=require"
                )
            },
            "legacy_shared_database_role",
        ),
        (
            {
                "DATABASE_URL": (
                    "postgresql://lab_projector:secret@db.internal:5432/crypto_strategy_lab"
                    "?sslmode=require"
                )
            },
            "workload_database_role_mismatch",
        ),
        ({"LAB_DEPLOYED": ""}, "deployed_flag_missing"),
        ({"LAB_AUTH_MODE": "trusted-demo"}, "identity_mode_must_be_oidc"),
        ({"LAB_OIDC_JWKS_URL": "https://other.example.test/jwks"}, "oidc_configuration_invalid"),
    ],
)
def test_missing_or_public_isolation_denies_public_multi_user(
    monkeypatch: pytest.MonkeyPatch, overrides: dict[str, str], reason: str
) -> None:
    configure(monkeypatch, **overrides)

    decision = evaluate_deployment_policy(expected_role="api")

    assert decision.public_multi_user_allowed is False
    assert reason in decision.denied_reasons
    assert decision.local_demo_allowed is False


@pytest.mark.parametrize(
    ("overrides", "allowed"),
    [
        ({"REDIS_URL": "redis://broker.internal:6379/0"}, False),
        ({"REDIS_URL": "rediss://broker.internal:6379/0"}, False),
        (
            {
                "REDIS_URL": "rediss://broker.internal:6379/0",
                "LAB_BROKER_PRIVATE": "1",
            },
            True,
        ),
        (
            {
                "REDIS_URL": "rediss://broker.example.com:6379/0",
                "LAB_BROKER_PRIVATE": "1",
            },
            False,
        ),
        (
            {
                "MODEL_SERVICE_URL": "https://model.internal/classify",
                "LAB_MODEL_PRIVATE": "1",
            },
            True,
        ),
        ({"MODEL_SERVICE_URL": "https://model.internal/classify"}, False),
        (
            {
                "MODEL_SERVICE_URL": "http://model.internal/classify",
                "LAB_MODEL_PRIVATE": "1",
            },
            False,
        ),
        (
            {
                "MODEL_SERVICE_URL": "https://model.example.com/classify",
                "LAB_MODEL_PRIVATE": "1",
            },
            False,
        ),
    ],
)
def test_optional_broker_and_model_endpoints_require_private_encrypted_transport(
    monkeypatch: pytest.MonkeyPatch, overrides: dict[str, str], allowed: bool
) -> None:
    configure(monkeypatch, **overrides)

    decision = evaluate_deployment_policy(expected_role="api")

    assert decision.public_multi_user_allowed is allowed


def test_origin_normalization_requires_exact_https_origin() -> None:
    assert normalize_origin("https://App.Example.Test:443/") == "https://app.example.test"
    assert normalize_origin("http://app.example.test") is None
    assert normalize_origin("https://*.example.test") is None
    assert normalize_origin("https://app.example.test/path") is None
