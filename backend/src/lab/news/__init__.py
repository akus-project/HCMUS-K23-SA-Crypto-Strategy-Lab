"""News and sentiment bounded context."""

from lab.news.analyzer import (
    GEMINI_SENTIMENT_MODEL,
    FinBertSentimentAnalyzer,
    FixedSentimentAnalyzer,
    GeminiSentimentAnalyzer,
)
from lab.news.classification import (
    ClassificationBacklog,
    ClassificationJob,
    ModelClassificationWorker,
    ModelCycleResult,
    PostgresClassificationJobQueue,
)
from lab.news.models import (
    NormalizedNewsItem,
    canonicalize_url,
    deterministic_news_id,
    extract_related_coins,
)
from lab.news.persistence import NewsRepository, SentimentRepository
from lab.news.ports import NewsProvider, NewsStore, SentimentAnalyzer, SentimentStore
from lab.news.rss import (
    COINDESK_RSS_URL,
    COINTELEGRAPH_RSS_URL,
    DEFAULT_RSS_USER_AGENT,
    MAX_RSS_RESPONSE_BYTES,
    SEC_PRESS_RELEASES_URL,
    RssNewsProvider,
    SecRssNewsProvider,
    create_default_news_providers,
    parse_rss_feed,
)
from lab.news.sentiment import (
    FINBERT_COMMIT,
    FINBERT_MODEL_VERSION,
    SCORE_MAPPING_VERSION,
    SentimentClassification,
    SentimentDistribution,
    SentimentLabel,
    SentimentProbabilities,
    SentimentSnapshot,
    build_sentiment_snapshot,
    compute_snapshot_input_hash,
    map_probabilities_v1,
)
from lab.news.service import (
    NewsCollectionResult,
    NewsCollectionService,
    SentimentBatchResult,
    SentimentService,
)
from lab.news.strategy import SentimentStrategy, register_sentiment_strategy

__all__ = [
    "COINDESK_RSS_URL",
    "COINTELEGRAPH_RSS_URL",
    "DEFAULT_RSS_USER_AGENT",
    "FINBERT_COMMIT",
    "FINBERT_MODEL_VERSION",
    "GEMINI_SENTIMENT_MODEL",
    "MAX_RSS_RESPONSE_BYTES",
    "SCORE_MAPPING_VERSION",
    "SEC_PRESS_RELEASES_URL",
    "ClassificationBacklog",
    "ClassificationJob",
    "FinBertSentimentAnalyzer",
    "FixedSentimentAnalyzer",
    "GeminiSentimentAnalyzer",
    "ModelClassificationWorker",
    "ModelCycleResult",
    "NewsCollectionResult",
    "NewsCollectionService",
    "NewsProvider",
    "NewsRepository",
    "NewsStore",
    "NormalizedNewsItem",
    "PostgresClassificationJobQueue",
    "RssNewsProvider",
    "SecRssNewsProvider",
    "SentimentAnalyzer",
    "SentimentBatchResult",
    "SentimentClassification",
    "SentimentDistribution",
    "SentimentLabel",
    "SentimentProbabilities",
    "SentimentRepository",
    "SentimentService",
    "SentimentSnapshot",
    "SentimentStore",
    "SentimentStrategy",
    "build_sentiment_snapshot",
    "canonicalize_url",
    "compute_snapshot_input_hash",
    "create_default_news_providers",
    "deterministic_news_id",
    "extract_related_coins",
    "map_probabilities_v1",
    "parse_rss_feed",
    "register_sentiment_strategy",
]
