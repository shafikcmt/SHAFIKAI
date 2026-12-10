"""Local text embeddings for memory search.

M3 uses a feature-hashing embedder: no AI provider, no cost, no data leaves the server, and
it is deterministic for tests. A provider-backed embedder can replace it later through the
gateway (with usage recorded) without changing callers.
"""

import hashlib
import math
import re

from .models import EMBEDDING_DIM

_WORD = re.compile(r"\w+", re.UNICODE)


def _features(text: str) -> list[str]:
    words = [w.lower() for w in _WORD.findall(text)]
    grams = [w[i : i + 3] for w in words for i in range(max(1, len(w) - 2))]
    return words + grams


def embed(text: str) -> list[float]:
    vec = [0.0] * EMBEDDING_DIM
    for feature in _features(text):
        h = int.from_bytes(hashlib.blake2b(feature.encode(), digest_size=8).digest(), "big")
        vec[h % EMBEDDING_DIM] += 1.0 if (h >> 63) & 1 else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]
