"""Embedding service using sentence-transformers."""

import logging
from typing import List

from sentence_transformers import SentenceTransformer

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Cache model at module level (loaded once at startup)
_model: SentenceTransformer | None = None


def _get_model() -> SentenceTransformer:
    """Get or load the embedding model."""
    global _model
    if _model is None:
        settings = get_settings()
        logger.info("Loading embedding model: %s", settings.EMBEDDING_MODEL)
        _model = SentenceTransformer(settings.EMBEDDING_MODEL)
    return _model


def embed_texts(texts: List[str], prefix: str = "passage") -> List[List[float]]:
    """
    Generate embeddings for a list of texts.
    multilingual-e5: use "passage: " for documents, "query: " for search.
    """
    if not texts:
        return []

    model = _get_model()
    prefixed = [f"{prefix}: {t}" for t in texts]
    # batch_size=8 — меньше памяти для серверов с ограниченным RAM
    embeddings = model.encode(prefixed, normalize_embeddings=True, batch_size=8)
    return embeddings.tolist()
