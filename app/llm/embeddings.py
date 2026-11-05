"""Deterministic local embeddings.

Groq's OpenAI-compatible API serves chat completions and does not serve
embedding models. Semantic memory still needs vectors, so when the configured
embedding model is local (or the gateway is Groq) we hash tokens into a fixed
unit vector. Same text always maps to the same vector; similar wording overlaps.
"""

import hashlib
import math
import re

from app.config.settings import get_settings

LOCAL_EMBEDDING_MODEL = "local-hash-v1"
EMBEDDING_DIM = 64


def uses_local_embeddings() -> bool:
    settings = get_settings()
    model = settings.openai_embedding_model.strip().lower()
    if model in {"local", LOCAL_EMBEDDING_MODEL}:
        return True
    base = (settings.openai_base_url or "").lower()
    return "groq.com" in base


def local_embed(texts: list[str], dim: int = EMBEDDING_DIM) -> list[list[float]]:
    return [_embed_one(text, dim) for text in texts]


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    grams: list[str] = []
    for word in words:
        grams.append(word)
        if len(word) >= 4:
            grams.append(word[:4])
    return grams or ["empty"]


def _embed_one(text: str, dim: int) -> list[float]:
    vector = [0.0] * dim
    for token in _tokens(text):
        digest = hashlib.sha256(token.encode()).digest()
        index = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[index] += sign
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]
