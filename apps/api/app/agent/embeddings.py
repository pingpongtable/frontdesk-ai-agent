"""Text embeddings behind a small interface, so the provider is pluggable."""

import hashlib
import math
import re
from typing import Protocol

from openai import AsyncOpenAI


class Embedder(Protocol):
    model: str

    async def embed(self, texts: list[str]) -> tuple[list[list[float]], int]:
        """Return one vector per text and the number of tokens billed."""
        ...


class OpenAICompatibleEmbedder:
    """Any OpenAI-compatible /embeddings endpoint (OpenRouter by default)."""

    def __init__(self, client: AsyncOpenAI, model: str, dimensions: int) -> None:
        self.client, self.model, self.dimensions = client, model, dimensions

    async def embed(self, texts: list[str]) -> tuple[list[list[float]], int]:
        response = await self.client.embeddings.create(model=self.model, input=texts)
        vectors = [list(d.embedding) for d in sorted(response.data, key=lambda d: d.index)]
        for v in vectors:
            if len(v) != self.dimensions:
                raise ValueError(
                    f"{self.model} returned {len(v)} dimensions, expected {self.dimensions}"
                )
        tokens = response.usage.total_tokens if response.usage else 0
        return vectors, tokens


_TOKEN = re.compile(r"[一-鿿]|[஀-௿]+|[^\W\d_]+|\d+", re.UNICODE)


class HashEmbedder:
    """Deterministic bag-of-words hashing embedder for offline mode and tests.

    Shares no meaning across synonyms, but texts that use the same words land close
    together, which is enough for retrieval tests and an offline demo.
    """

    def __init__(self, dimensions: int, model: str = "offline/hash") -> None:
        self.dimensions, self.model = dimensions, model

    async def embed(self, texts: list[str]) -> tuple[list[list[float]], int]:
        return [self._one(t) for t in texts], 0

    def _one(self, text: str) -> list[float]:
        vec = [0.0] * self.dimensions
        for token in _TOKEN.findall(text.lower()):
            h = int.from_bytes(hashlib.blake2b(token.encode(), digest_size=8).digest(), "big")
            vec[h % self.dimensions] += 1.0 if (h >> 63) & 1 else -1.0
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norm for x in vec]


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)
