"""Deterministic hashing embeddings (mock). Live embedding providers plug in here later."""

import hashlib
import math
import re

from django.conf import settings

_WORD = re.compile(r"\w+", re.UNICODE)


def embed(text: str) -> list[float]:
    dim = settings.EMBEDDING_DIM
    vec = [0.0] * dim
    for word in _WORD.findall(text.lower()):
        h = int.from_bytes(hashlib.sha256(word.encode()).digest()[:8], "big")
        vec[h % dim] += 1.0 if (h >> 63) == 0 else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]
