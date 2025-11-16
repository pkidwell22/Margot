"""Tests for embedding generation utilities."""
import pytest
from app.services.memory.embeddings import (
    generate_embedding,
    generate_embeddings,
    embedding_to_pgvector,
    pgvector_to_embedding
)


@pytest.mark.asyncio
async def test_embedding_generation():
    """Test generating single embedding."""
    text = "Margot uses Qwen3-235B as its main coordinator"
    embedding = await generate_embedding(text)

    assert len(embedding) == 1536
    assert all(isinstance(x, float) for x in embedding)
    print(f"✓ Generated embedding with {len(embedding)} dimensions")


@pytest.mark.asyncio
async def test_batch_embeddings():
    """Test batch embedding generation."""
    texts = [
        "First text about AI",
        "Second text about memory",
        "Third text about embeddings"
    ]

    embeddings = await generate_embeddings(texts)

    assert len(embeddings) == 3
    assert all(len(emb) == 1536 for emb in embeddings)
    print(f"✓ Generated {len(embeddings)} embeddings in batch")


@pytest.mark.asyncio
async def test_embedding_consistency():
    """Test that same text generates similar embeddings."""
    text = "Test consistency"

    # Generate same embedding twice
    embedding1 = await generate_embedding(text)
    embedding2 = await generate_embedding(text)

    # Should be identical or extremely similar
    assert len(embedding1) == len(embedding2)

    # Calculate simple similarity (not exact due to potential API variance)
    matches = sum(1 for a, b in zip(embedding1, embedding2) if abs(a - b) < 0.001)
    similarity_ratio = matches / len(embedding1)

    assert similarity_ratio > 0.95  # At least 95% similar
    print(f"✓ Embeddings are {similarity_ratio * 100:.1f}% similar")


def test_pgvector_conversion():
    """Test pgvector string conversion."""
    embedding = [0.1, 0.2, 0.3, -0.4]

    # Convert to pgvector string
    vector_string = embedding_to_pgvector(embedding)
    assert vector_string == '[0.1,0.2,0.3,-0.4]'
    print(f"✓ Converted to pgvector: {vector_string}")

    # Convert back
    recovered = pgvector_to_embedding(vector_string)
    assert len(recovered) == len(embedding)
    assert all(abs(a - b) < 0.0001 for a, b in zip(embedding, recovered))
    print(f"✓ Recovered embedding: {recovered}")


def test_pgvector_roundtrip():
    """Test roundtrip conversion to/from pgvector format."""
    original = [1.5, -2.3, 0.0, 4.7, -0.9]

    # Roundtrip conversion
    pgvector_str = embedding_to_pgvector(original)
    recovered = pgvector_to_embedding(pgvector_str)

    # Should be identical
    assert recovered == original
    print("✓ Roundtrip conversion successful")


@pytest.mark.asyncio
async def test_empty_text_handling():
    """Test handling of empty or invalid text."""
    # Empty text should raise an error
    with pytest.raises(ValueError):
        await generate_embedding("")

    with pytest.raises(ValueError):
        await generate_embedding("   ")  # Only whitespace


@pytest.mark.asyncio
async def test_batch_with_empty_list():
    """Test batch generation with empty list."""
    # Empty list should raise an error
    with pytest.raises(ValueError):
        await generate_embeddings([])


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
