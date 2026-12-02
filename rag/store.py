"""Векторное хранилище. Ответ задачи — в приватной мете, не в индексируемом тексте."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from core.gigachat_client import GigaChatClient
from rag.embeddings import Embedder
from rag.textbooks import list_textbooks, load_textbook

INDEX_DIR = Path("data/index")


@dataclass
class Chunk:
    id: str
    textbook_id: str
    subject: str
    chapter: str
    skill_id: str
    kind: str
    text: str
    meta: dict = field(default_factory=dict)


def build_chunks(tb: dict) -> list[Chunk]:
    chunks: list[Chunk] = []
    tid = tb.get("id", "unknown")
    for ci, ch in enumerate(tb.get("chapters", []), 1):
        for sk in ch.get("skills", []):
            sid = sk.get("skill_id", "custom")
            base = dict(textbook_id=tid, subject=tb.get("subject", "—"),
                        chapter=ch.get("title", "—"), skill_id=sid)
            order = {"seq": sk.get("sequence", 0), "chapter_idx": ci,
                     "book_title": sk.get("book_title", sk.get("title", ""))}
            for i, para in enumerate(sk.get("theory", [])):
                chunks.append(Chunk(id=f"{tid}:{sid}:th{i}", kind="theory",
                                    text=f"{sk.get('title', '')}. {para}", meta=dict(order), **base))
            if sk.get("method"):
                chunks.append(Chunk(id=f"{tid}:{sid}:m", kind="method",
                                    text=f"{sk.get('title', '')}. Алгоритм: " + " → ".join(sk["method"]),
                                    meta=dict(order), **base))
            for t in sk.get("tasks", []):
                chunks.append(Chunk(id=f"{tid}:{sid}:{t.get('id', 't')}", kind="task",
                                    text=f"{sk.get('title', '')}. Условие: {t.get('prompt', '')}",
                                    meta={**order, "task": t}, **base))
    return chunks


class VectorStore:
    def __init__(self, chunks: list[dict], vectors: np.ndarray, backend: str, embedder: Embedder):
        self.chunks, self.vectors, self.backend, self.embedder = chunks, vectors, backend, embedder

    @classmethod
    def build(cls, client: GigaChatClient) -> "VectorStore":
        emb = Embedder(client)
        chunks: list[dict] = []
        for info in list_textbooks():
            chunks += [asdict(c) for c in build_chunks(load_textbook(info["path"]))]
        vecs, backend = emb.encode([c["text"] for c in chunks])
        return cls(chunks, vecs, backend, emb)

    def save(self) -> None:
        INDEX_DIR.mkdir(parents=True, exist_ok=True)
        np.save(INDEX_DIR / "vectors.npy", self.vectors)
        (INDEX_DIR / "index.json").write_text(
            json.dumps({"backend": self.backend, "chunks": self.chunks}, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, client: GigaChatClient) -> "VectorStore":
        vp, ip = INDEX_DIR / "vectors.npy", INDEX_DIR / "index.json"
        if vp.exists() and ip.exists():
            data = json.loads(ip.read_text(encoding="utf-8"))
            return cls(data["chunks"], np.load(vp), data["backend"], Embedder(client))
        store = cls.build(client)
        store.save()
        return store

    def search(self, query: str, k: int = 6, textbook_id: str | None = None,
               skill_id: str | None = None, kinds: list[str] | None = None) -> list[dict]:
        if not self.chunks:
            return []
        mask = np.array([
            (textbook_id is None or c["textbook_id"] == textbook_id)
            and (skill_id is None or c["skill_id"] == skill_id)
            and (kinds is None or c["kind"] in kinds) for c in self.chunks])
        if not mask.any():
            return []
        qv, _ = self.embedder.encode([query], force=self.backend)
        sims = np.where(mask, self.vectors @ qv[0], -1e9)
        top = np.argsort(-sims)[:k]
        return [{**self.chunks[i], "score": round(float(sims[i]), 4)} for i in top if sims[i] > -1e8]

    def stats(self) -> dict:
        by_kind: dict[str, int] = {}
        for c in self.chunks:
            by_kind[c["kind"]] = by_kind.get(c["kind"], 0) + 1
        return {"чанков": len(self.chunks), "бэкенд": self.backend,
                "размерность": int(self.vectors.shape[1]) if len(self.chunks) else 0,
                "по типам": by_kind, "учебников": len({c["textbook_id"] for c in self.chunks})}


if __name__ == "__main__":
    s = VectorStore.build(GigaChatClient())
    s.save()
    print("Индекс собран:", json.dumps(s.stats(), ensure_ascii=False, indent=2))