"""Local embedding fallback used when the chat provider has no embedding API."""

from app.llm.embeddings import local_embed
from app.memory.semantic import _cosine


def test_local_embed_is_deterministic_and_normalized() -> None:
    first = local_embed(["express shipping is preferred"])
    second = local_embed(["express shipping is preferred"])
    assert first == second
    assert len(first[0]) == 64
    norm = sum(value * value for value in first[0]) ** 0.5
    assert abs(norm - 1.0) < 1e-6


def test_similar_phrases_score_higher_than_unrelated_text() -> None:
    vectors = local_embed(
        [
            "my preferred shipping method is express",
            "preferred shipping method express",
            "quarterly revenue forecast for satellites",
        ]
    )
    related = _cosine(vectors[0], vectors[1])
    unrelated = _cosine(vectors[0], vectors[2])
    assert related > unrelated
    assert related > 0.3
