import pytest

from app.agents import embeddings


def test_embedding_vector_validation_rejects_wrong_dimensions_and_zero_vectors(monkeypatch):
    monkeypatch.setattr(embeddings.settings, "embedding_dimensions", 3)
    assert embeddings._valid_vector([1, 2]) is None
    assert embeddings._valid_vector([0, 0, 0]) is None
    assert embeddings._valid_vector([1, float("nan"), 0]) is None
    assert embeddings._valid_vector([1, 2, 3]) == [1.0, 2.0, 3.0]


@pytest.mark.asyncio
async def test_embedding_provider_is_optional_without_api_key(monkeypatch):
    monkeypatch.setattr(embeddings.settings, "google_api_key", None)
    assert await embeddings.embed_texts(["a document"]) is None

