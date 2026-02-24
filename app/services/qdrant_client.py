"""Qdrant vector store client."""

import logging
import uuid
from typing import List, Optional

import httpx
from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import UnexpectedResponse
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    Filter,
    FieldCondition,
    MatchValue,
)

from app.core.config import get_settings
from app.services.embedding import embed_texts

logger = logging.getLogger(__name__)

COLLECTION_NAME = "entrepreneur_docs"
VECTOR_SIZE = 384  # multilingual-e5-small outputs 384-dim vectors
SCORE_THRESHOLD = 0.5


def _get_client() -> QdrantClient:
    """Get Qdrant client."""
    settings = get_settings()
    return QdrantClient(host=settings.QDRANT_HOST, port=settings.QDRANT_PORT)


def _ensure_collection(client: QdrantClient) -> None:
    """Create collection if it doesn't exist."""
    collections = client.get_collections().collections
    if not any(c.name == COLLECTION_NAME for c in collections):
        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
        )
        logger.info("Created Qdrant collection: %s (dim=%s)", COLLECTION_NAME, VECTOR_SIZE)


def _embed_query(query: str) -> List[float]:
    """Embed query with 'query: ' prefix for multilingual-e5."""
    embeddings = embed_texts([query], prefix="query")
    return embeddings[0] if embeddings else []


def add_document_chunks(
    doc_id: str,
    chunks: List[str],
    is_active: bool = True,
    db_session=None,
) -> int:
    """
    Add document chunks to Qdrant and optionally save to PostgreSQL.
    Returns number of chunks added.
    """
    if not chunks:
        return 0

    client = _get_client()
    _ensure_collection(client)

    # Get embeddings (passage-style for storage)
    embeddings = embed_texts(chunks)

    points = []
    for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
        point_id = str(uuid.uuid4())
        points.append(
            PointStruct(
                id=point_id,
                vector=embedding,
                payload={
                    "doc_id": doc_id,
                    "chunk_index": i,
                    "is_active": is_active,
                    "content": chunk,
                },
            )
        )

    try:
        client.upsert(collection_name=COLLECTION_NAME, points=points)
    except UnexpectedResponse as e:
        if "expected dim" in str(e):
            logger.warning("Collection has wrong vector size, recreating: %s", e)
            client.delete_collection(COLLECTION_NAME)
            client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
            )
            client.upsert(collection_name=COLLECTION_NAME, points=points)
        else:
            raise
    logger.info("Added %d chunks for document %s to Qdrant", len(points), doc_id)
    return len(points)


def _search_via_http(query_vector: List[float], limit: int, score_threshold: float) -> List[dict]:
    """Fallback: use raw HTTP search API (works with Qdrant 1.7+)."""
    settings = get_settings()
    url = f"{settings.qdrant_url}/collections/{COLLECTION_NAME}/points/search"
    payload = {
        "vector": query_vector,
        "filter": {"must": [{"key": "is_active", "match": {"value": True}}]},
        "limit": limit,
        "with_payload": True,
        "score_threshold": score_threshold,
    }
    with httpx.Client(timeout=30.0) as http:
        resp = http.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
    result = data.get("result", [])
    return [
        {
            "score": hit.get("score", 0.0),
            "doc_id": hit.get("payload", {}).get("doc_id"),
            "chunk_index": hit.get("payload", {}).get("chunk_index"),
            "content": hit.get("payload", {}).get("content", ""),
            "point_id": str(hit.get("id", "")),
        }
        for hit in result
    ]


def search_similar(
    query: str,
    limit: int = 5,
    score_threshold: float = SCORE_THRESHOLD,
) -> List[dict]:
    """
    Search for similar chunks. Only returns chunks from active documents.
    Returns list of dicts with: score, doc_id, chunk_index, content.
    """
    client = _get_client()
    _ensure_collection(client)

    query_vector = _embed_query(query)

    try:
        response = client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vector,
            query_filter=Filter(
                must=[FieldCondition(key="is_active", match=MatchValue(value=True))]
            ),
            limit=limit,
            score_threshold=score_threshold,
        )
        return [
            {
                "score": hit.score,
                "doc_id": hit.payload.get("doc_id"),
                "chunk_index": hit.payload.get("chunk_index"),
                "content": hit.payload.get("content", ""),
                "point_id": str(hit.id),
            }
            for hit in response.points
        ]
    except UnexpectedResponse as e:
        if e.status_code == 404:
            logger.info("query_points not available (old Qdrant?), using HTTP search API")
            return _search_via_http(query_vector, limit, score_threshold)
        raise


def delete_document_chunks(doc_id: str) -> None:
    """Delete all chunks for a document from Qdrant."""
    client = _get_client()
    client.delete(
        collection_name=COLLECTION_NAME,
        points_selector=Filter(
            must=[FieldCondition(key="doc_id", match=MatchValue(value=doc_id))]
        ),
    )
    logger.info("Deleted chunks for document %s from Qdrant", doc_id)


def update_document_active_status(doc_id: str, is_active: bool) -> None:
    """Update is_active in payload for all points of a document."""
    client = _get_client()
    # Qdrant 1.7+ supports update_vectors and set_payload
    # For payload update we use: client.set_payload with filter
    try:
        client.set_payload(
            collection_name=COLLECTION_NAME,
            payload={"is_active": is_active},
            points=Filter(
                must=[FieldCondition(key="doc_id", match=MatchValue(value=doc_id))]
            ),
        )
        logger.info("Updated is_active=%s for document %s in Qdrant", is_active, doc_id)
    except Exception as e:
        logger.warning("Could not update payload in Qdrant: %s. Re-indexing may be needed.", e)
