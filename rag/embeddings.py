"""Эмбеддинги: GigaChat + дисковый кэш. Без ключа — детерминированный локальный фолбэк."""
from __future__ import annotations

import hashlib
import json
import math
import re
import zlib
from collections import Counter
from pathlib import Path

import numpy as np

from core.gigachat_client import GigaChatClient, GigaChatError

CACHE_PATH = Path("data/index/emb_cache.json")
LOCAL_DIM = 1024


def _normalize(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return v / n


def _features(text: str) -> list[str]:
    t = re.sub(r"[^a-zа-яё0-9 ]", " ", text.lower().replace("ё", "е"))
    t = re.sub(r"\s+", " ", t).strip()
    return t.split() + [t[i:i + 4] for i in range(max(0, len(t) - 3))]


class Embedder:
    def __init__(self, client: GigaChatClient, use_cache: bool = True):
        self.client = client
        self.use_cache = use_cache
        self.last_error: str | None = None
        self._cache: dict = {}
        if use_cache and CACHE_PATH.exists():
            try:
                self._cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            except Exception:
                self._cache = {}

    @property
    def preferred(self) -> str:
        return "local" if self.client.mock else "gigachat"

    def _key(self, backend: str, text: str) -> str:
        tag = self.client.embed_model if backend == "gigachat" else str(LOCAL_DIM)
        return f"{backend}:{tag}:{hashlib.sha1(text.encode('utf-8')).hexdigest()}"

    def _flush(self) -> None:
        if not self.use_cache:
            return
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(json.dumps(self._cache), encoding="utf-8")

    def encode(self, texts: list[str], force: str | None = None,
               batch: int = 16) -> tuple[np.ndarray, str]:
        if not texts:
            return np.zeros((0, LOCAL_DIM), dtype=np.float32), "local"
        backend = force or self.preferred
        if backend == "gigachat":
            try:
                return self._remote(texts, batch), "gigachat"
            except GigaChatError as e:
                self.last_error = str(e)
        return self._local(texts), "local"

    def _remote(self, texts: list[str], batch: int) -> np.ndarray:
        out: list = [None] * len(texts)
        todo, idx = [], []
        for i, t in enumerate(texts):
            cached = self._cache.get(self._key("gigachat", t))
            if cached is not None:
                out[i] = cached
            else:
                todo.append(t)
                idx.append(i)
        for s in range(0, len(todo), batch):
            part = todo[s:s + batch]
            for t, v in zip(part, self.client.embeddings(part)):
                self._cache[self._key("gigachat", t)] = v
        for i, t in zip(idx, todo):
            out[i] = self._cache[self._key("gigachat", t)]
        self._flush()
        return _normalize(np.asarray(out, dtype=np.float32))

    def _local(self, texts: list[str]) -> np.ndarray:
        m = np.zeros((len(texts), LOCAL_DIM), dtype=np.float32)
        for r, t in enumerate(texts):
            for feat, cnt in Counter(_features(t)).items():
                h = zlib.crc32(feat.encode("utf-8"))
                sign = 1.0 if h & 1 else -1.0
                m[r, (h >> 1) % LOCAL_DIM] += sign * (1.0 + math.log(cnt))
        return _normalize(m)