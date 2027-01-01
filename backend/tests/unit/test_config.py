import pytest

from lab.config import ConfigurationError, active_sentiment_model_version, database_url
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
