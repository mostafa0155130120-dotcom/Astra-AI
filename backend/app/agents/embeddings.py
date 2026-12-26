"""Lightweight Gemini embedding client using the existing httpx dependency.

Vectors are stored as JSON on each chunk; no local ML runtime or vector extension is required.
"""
import math
import httpx

from app.core.config import settings

_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents"


def embeddings_enabled() -> bool:
    return bool(settings.allow_remote_ai and settings.google_api_key and not settings.local_model)


def _valid_vector(values) -> list[float] | None:
    if not isinstance(values, (list, tuple)) or len(values) != settings.embedding_dimensions:
        return None
    try:
        vector = [float(value) for value in values]
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(value) for value in vector):
        return None
    if math.sqrt(sum(value * value for value in vector)) <= 0:
        return None
    return vector


async def embed_texts(texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]] | None:
    """Embed texts in bounded batches; return None on failure for lexical fallback."""
    if not embeddings_enabled() or not texts:
        return None
    cleaned = [str(value or "").strip()[:12000] for value in texts]
    if any(not value for value in cleaned):
        return None
    output: list[list[float]] = []
    url = _API_URL.format(model=settings.embedding_model)
    headers = {"x-goog-api-key": settings.google_api_key or ""}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0)) as client:
            for start in range(0, len(cleaned), 64):
                batch = cleaned[start:start + 64]
                payload = {
                    "requests": [
                        {
                            "model": f"models/{settings.embedding_model}",
                            "content": {"parts": [{"text": value}]},
                            "taskType": task_type,
                            "outputDimensionality": settings.embedding_dimensions,
                        }
                        for value in batch
                    ]
                }
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                rows = response.json().get("embeddings", [])
                if len(rows) != len(batch):
                    return None
                vectors = [_valid_vector(row.get("values")) for row in rows]
                if any(vector is None for vector in vectors):
                    return None
                output.extend(vectors)
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        # Never log provider URLs, request headers, or API credentials.
        return None
    return output if len(output) == len(cleaned) else None
