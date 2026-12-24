"""Sentiment analyzer adapters implementing the SentimentAnalyzer port."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any

import httpx

from lab.news.sentiment import (
    FINBERT_COMMIT,
    FINBERT_MODEL_VERSION,
    SCORE_MAPPING_VERSION,
    SentimentProbabilities,
)

GEMINI_SENTIMENT_MODEL = "gemini-3.5-flash-lite"
GEMINI_GENERATE_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


class FixedSentimentAnalyzer:
    """Deterministic analyzer for unit/integration tests and CI without model downloads."""

    def __init__(
        self,
        *,
        responses: Mapping[str, SentimentProbabilities] | None = None,
        default: SentimentProbabilities | None = None,
        handler: Callable[[str], SentimentProbabilities] | None = None,
        model_version: str = FINBERT_MODEL_VERSION,
        score_mapping_version: str = SCORE_MAPPING_VERSION,
    ) -> None:
        self._responses = dict(responses or {})
        self._default = default or SentimentProbabilities(
            positive=0.1,
            neutral=0.8,
            negative=0.1,
        )
        self._handler = handler
        self._model_version = model_version
        self._score_mapping_version = score_mapping_version

    @property
    def model_version(self) -> str:
        return self._model_version

    @property
    def score_mapping_version(self) -> str:
        return self._score_mapping_version

    def analyze(self, text: str) -> SentimentProbabilities:
        if self._handler is not None:
            return self._handler(text)
        return self._responses.get(text, self._default)


class FinBertSentimentAnalyzer:
    """Lazy-loading Hugging Face ProsusAI/finbert adapter pinned to an exact commit."""

    def __init__(
        self,
        *,
        model_id: str = "ProsusAI/finbert",
        revision: str = FINBERT_COMMIT,
        local_files_only: bool = True,
    ) -> None:
        self._model_id = model_id
        self._revision = revision
        self._local_files_only = local_files_only
        self._tokenizer: Any = None
        self._model: Any = None

    @property
    def model_version(self) -> str:
        return f"{self._model_id}@{self._revision}"

    @property
    def score_mapping_version(self) -> str:
        return SCORE_MAPPING_VERSION

    def _ensure_loaded(self) -> tuple[Any, Any, Any]:
        import importlib

        torch = importlib.import_module("torch")
        if self._tokenizer is None or self._model is None:
            transformers = importlib.import_module("transformers")
            self._tokenizer = transformers.AutoTokenizer.from_pretrained(
                self._model_id,
                revision=self._revision,
                local_files_only=self._local_files_only,
            )
            self._model = transformers.AutoModelForSequenceClassification.from_pretrained(
                self._model_id,
                revision=self._revision,
                local_files_only=self._local_files_only,
            )
            self._model.eval()
        return torch, self._tokenizer, self._model

    def analyze(self, text: str) -> SentimentProbabilities:
        torch, tokenizer, model = self._ensure_loaded()
        encoded = tokenizer(text, return_tensors="pt", truncation=True, max_length=512)
        with torch.no_grad():
            logits = model(**encoded).logits
            probs = torch.softmax(logits, dim=-1).squeeze(0).tolist()
        id2label = {int(k): str(v).lower() for k, v in model.config.id2label.items()}
        by_label = {id2label[idx]: float(prob) for idx, prob in enumerate(probs)}
        return SentimentProbabilities(
            positive=by_label["positive"],
            neutral=by_label["neutral"],
            negative=by_label["negative"],
        )


class GeminiSentimentAnalyzer:
    """Gemini API adapter implementing the SentimentAnalyzer port via httpx."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = GEMINI_SENTIMENT_MODEL,
        client: httpx.Client | None = None,
        timeout_seconds: float = 15.0,
    ) -> None:
        cleaned_key = api_key.strip()
        cleaned_model = model.strip()
        if not cleaned_key:
            raise ValueError("api_key must not be empty")
        if not cleaned_model:
            raise ValueError("model must not be empty")
        self._api_key = cleaned_key
        self._model = cleaned_model
        self._client = client
        self._timeout_seconds = timeout_seconds

    @property
    def model_version(self) -> str:
        return self._model

    @property
    def score_mapping_version(self) -> str:
        return SCORE_MAPPING_VERSION

    def analyze(self, text: str) -> SentimentProbabilities:
        payload = {
            "contents": [
                {
                    "parts": [
                        {
                            "text": (
                                "Classify the crypto market sentiment of this news item. "
                                "Return ONLY a JSON object with keys positive, neutral, negative "
                                "whose non-negative float values sum to 1.0.\n\n"
                                f"News:\n{text}"
                            )
                        }
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        }
        headers = {"x-goog-api-key": self._api_key}
        url = GEMINI_GENERATE_URL.format(model=self._model)
        if self._client is not None:
            response = self._client.post(url, headers=headers, json=payload)
        else:
            with httpx.Client(timeout=self._timeout_seconds) as owned_client:
                response = owned_client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        body = response.json()
        raw_text = body["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(raw_text)
        pos = max(0.0, float(parsed["positive"]))
        neu = max(0.0, float(parsed["neutral"]))
        neg = max(0.0, float(parsed["negative"]))
        total = pos + neu + neg
        if total <= 0.0:
            raise ValueError("Gemini sentiment probabilities must sum to a positive value")
        return SentimentProbabilities(
            positive=pos / total,
            neutral=neu / total,
            negative=neg / total,
        )
