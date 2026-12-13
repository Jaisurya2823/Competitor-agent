"""
memory/vector_store.py — Pinecone vector store with in-memory fallback.
When PINECONE_API_KEY is missing, uses a simple in-memory list for retrieval.
"""
from __future__ import annotations
from functools import lru_cache
from typing import Any
import structlog

log = structlog.get_logger(__name__)

EMBEDDING_DIM = 1536  # text-embedding-3-small


class InMemoryVectorStore:
    """Fallback store when Pinecone is unavailable — BM25-style keyword search."""
    def __init__(self):
        self._chunks: list[dict] = []
        log.info("vector_store.using_in_memory_fallback")

    def upsert_chunks(self, chunks: list[dict[str, Any]], batch_size: int = 100) -> None:
        for c in chunks:
            self._chunks.append({
                "id":       c["id"],
                "text":     c["text"],
                "metadata": c.get("metadata", {}),
                "score":    1.0,
            })
        log.debug("vector_store.in_memory_upserted", count=len(chunks), total=len(self._chunks))

    def similarity_search(self, query: str, k: int = 12, filter: dict | None = None) -> list[dict]:
        """Simple keyword overlap scoring — no embeddings needed."""
        q_words = set(query.lower().split())
        scored = []
        for chunk in self._chunks:
            text = chunk.get("text", "").lower()
            overlap = sum(1 for w in q_words if w in text)
            if overlap > 0:
                scored.append({**chunk, "score": overlap / max(len(q_words), 1)})
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:k]


class PineconeVectorStore:
    """Production Pinecone vector store with OpenAI embeddings."""
    def __init__(self):
        from pinecone import Pinecone, ServerlessSpec
        from openai import OpenAI
        from core.config import settings

        self._settings = settings
        self._openai = OpenAI(api_key=settings.openai_api_key)
        self._pc = Pinecone(api_key=settings.pinecone_api_key)
        self._ServerlessSpec = ServerlessSpec
        self._index = self._get_or_create_index()
        log.info("vector_store.pinecone_connected", index=settings.pinecone_index)

    def _get_or_create_index(self):
        from core.config import settings
        existing = [i.name for i in self._pc.list_indexes()]
        if settings.pinecone_index not in existing:
            log.info("vector_store.creating_index", name=settings.pinecone_index)
            self._pc.create_index(
                name=settings.pinecone_index,
                dimension=EMBEDDING_DIM,
                metric="cosine",
                spec=self._ServerlessSpec(cloud="aws", region="us-east-1"),
            )
        return self._pc.Index(settings.pinecone_index)

    def _embed(self, texts: list[str]) -> list[list[float]]:
        response = self._openai.embeddings.create(
            model=self._settings.embedding_model,
            input=texts,
        )
        return [item.embedding for item in response.data]

    def upsert_chunks(self, chunks: list[dict[str, Any]], batch_size: int = 100) -> None:
        if not chunks:
            return
        texts = [c["text"] for c in chunks]
        all_embeddings: list[list[float]] = []
        for i in range(0, len(texts), 100):
            all_embeddings.extend(self._embed(texts[i:i + 100]))

        vectors = []
        for chunk, emb in zip(chunks, all_embeddings):
            meta = {k: v for k, v in chunk["metadata"].items()
                    if isinstance(v, (str, int, float, bool))}
            # Store text in metadata so retrieval returns it
            meta["text"] = chunk["text"][:1000]
            vectors.append({"id": chunk["id"], "values": emb, "metadata": meta})

        for i in range(0, len(vectors), batch_size):
            self._index.upsert(vectors=vectors[i:i + batch_size])
        log.debug("vector_store.upserted", count=len(vectors))

    def similarity_search(self, query: str, k: int = 12, filter: dict | None = None) -> list[dict]:
        q_emb = self._embed([query])[0]
        params: dict[str, Any] = {"vector": q_emb, "top_k": k, "include_metadata": True}
        if filter:
            params["filter"] = filter
        results = self._index.query(**params)
        chunks = []
        for match in results.get("matches", []):
            meta = match.get("metadata", {})
            chunks.append({
                "id":       match["id"],
                "score":    match["score"],
                "text":     meta.get("text", ""),   # ← fixed: text stored in metadata
                "metadata": meta,
            })
        return chunks


@lru_cache(maxsize=1)
def get_vector_store():
    from core.config import settings
    if settings.has_vector_store:
        try:
            return PineconeVectorStore()
        except Exception as exc:
            log.warning("vector_store.pinecone_failed_using_memory", error=str(exc))
    return InMemoryVectorStore()
