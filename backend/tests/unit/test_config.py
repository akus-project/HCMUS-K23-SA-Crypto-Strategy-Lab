from pathlib import Path

import pytest

from lab.config import (
    DEFAULT_SENTIMENT_SEARCH_MAX_CANDIDATES,
    WORKLOAD_ROLES,
    ConfigurationError,
    active_sentiment_model_version,
    database_url,
    secret_value,
    sentiment_search_approval,
    workload_role,
)
from lab.news.sentiment import FINBERT_MODEL_VERSION


def test_database_url_requires_environment_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ConfigurationError, match="DATABASE_URL"):
        database_url()


def test_database_url_returns_configured_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://lab:local-only@db/lab")
    monkeypatch.delenv("DATABASE_URL_FILE", raising=False)

    assert database_url() == "postgresql://lab:local-only@db/lab"


def test_secret_value_reads_scoped_file_and_rejects_missing_or_empty_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    secret_path = tmp_path / "database-url"
    secret_path.write_text("postgresql://lab_api:file-secret@db/lab\n", encoding="utf-8")
    monkeypatch.setenv("DATABASE_URL", "postgresql://lab_api:env-secret@db/lab")
    monkeypatch.setenv("DATABASE_URL_FILE", str(secret_path))

    assert secret_value("DATABASE_URL") == "postgresql://lab_api:file-secret@db/lab"
    assert database_url() == "postgresql://lab_api:file-secret@db/lab"

    secret_path.write_text(" \n", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="DATABASE_URL_FILE is empty"):
        secret_value("DATABASE_URL")

    monkeypatch.setenv("DATABASE_URL_FILE", str(tmp_path / "missing"))
    with pytest.raises(ConfigurationError, match="DATABASE_URL_FILE is not readable"):
        secret_value("DATABASE_URL")


@pytest.mark.parametrize(("role", "database_role"), sorted(WORKLOAD_ROLES.items()))
def test_database_url_enforces_configured_workload_role(
    monkeypatch: pytest.MonkeyPatch, role: str, database_role: str
) -> None:
    monkeypatch.setenv("LAB_WORKLOAD_ROLE", role)
    monkeypatch.setenv("DATABASE_URL", f"postgresql://{database_role}:local@db/lab")
    monkeypatch.delenv("LAB_PUBLIC_MULTI_USER", raising=False)

    assert workload_role() == role
    assert database_url() == f"postgresql://{database_role}:local@db/lab"

    for wrong_role in ("lab_app", "lab_migrator", "postgres", WORKLOAD_ROLES["api"]):
        if wrong_role == database_role:
            continue
        monkeypatch.setenv("DATABASE_URL", f"postgresql://{wrong_role}:local@db/lab")
        with pytest.raises(ConfigurationError, match="configured workload role"):
            database_url()


def test_database_url_rejects_unknown_workload_role(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LAB_WORKLOAD_ROLE", "browser")
    monkeypatch.setenv("DATABASE_URL", "postgresql://lab_api:local@db/lab")

    with pytest.raises(ConfigurationError, match="LAB_WORKLOAD_ROLE"):
        database_url()


def test_public_multi_user_database_url_requires_a_workload_role(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LAB_PUBLIC_MULTI_USER", "1")
    monkeypatch.delenv("LAB_WORKLOAD_ROLE", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://lab_api:local@db/lab")

    with pytest.raises(ConfigurationError, match="LAB_WORKLOAD_ROLE"):
        database_url()


def test_active_sentiment_model_uses_pinned_model_even_when_gemini_key_exists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SENTIMENT_MODEL_VERSION", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "local-only-key")

    assert active_sentiment_model_version() == FINBERT_MODEL_VERSION


def test_sentiment_search_approval_requires_explicit_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SENTIMENT_SEARCH_APPROVED", raising=False)
    monkeypatch.delenv("SENTIMENT_SEARCH_MAX_CANDIDATES", raising=False)
    assert sentiment_search_approval().approved is False

    monkeypatch.setenv("SENTIMENT_SEARCH_APPROVED", "1")
    approval = sentiment_search_approval()
    assert approval.approved is True
    assert approval.max_candidates == DEFAULT_SENTIMENT_SEARCH_MAX_CANDIDATES

    monkeypatch.setenv("SENTIMENT_SEARCH_MAX_CANDIDATES", "3")
    assert sentiment_search_approval().max_candidates == 3

    monkeypatch.setenv("SENTIMENT_SEARCH_MAX_CANDIDATES", "0")
    with pytest.raises(ConfigurationError):
        sentiment_search_approval()
