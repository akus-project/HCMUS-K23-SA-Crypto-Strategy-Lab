import pytest

from lab.config import (
    DEFAULT_SENTIMENT_SEARCH_MAX_CANDIDATES,
    ConfigurationError,
    active_sentiment_model_version,
    database_url,
    sentiment_search_approval,
)
from lab.news.sentiment import FINBERT_MODEL_VERSION


def test_database_url_requires_environment_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ConfigurationError, match="DATABASE_URL"):
        database_url()


def test_database_url_returns_configured_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://lab:local-only@db/lab")

    assert database_url() == "postgresql://lab:local-only@db/lab"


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
