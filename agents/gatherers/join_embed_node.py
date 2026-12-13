"""
agents/gatherers/join_embed_node.py — Deduplicates, chunks, and embeds docs.
Works with both Pinecone and in-memory vector store.
"""
from __future__ import annotations
import hashlib
from core.state import AgentState, SourceDoc
from core.config import settings
import structlog

log = structlog.get_logger(__name__)


def join_and_embed_node(state: AgentState) -> dict:
    raw_docs: list[SourceDoc] = state.get("raw_docs", [])

    # Deduplicate by fingerprint
    seen: set[str] = set()
    unique_docs: list[SourceDoc] = []
    for doc in raw_docs:
        fp = doc.get("fingerprint", "")
        if fp and fp not in seen:
            seen.add(fp)
            unique_docs.append(doc)
        elif not fp:
            unique_docs.append(doc)

    log.info("join_embed.dedup", raw=len(raw_docs), unique=len(unique_docs))

    if not unique_docs:
        log.warning("join_embed.no_docs")
        return {"embeddings": []}

    # Chunk documents
    try:
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            length_function=len,
        )
        use_splitter = True
    except ImportError:
        log.warning("join_embed.splitter_unavailable_using_raw")
        use_splitter = False

    chunks: list[dict] = []
    for doc in unique_docs:
        content = doc.get("content", "").strip()
        if not content:
            continue

        if use_splitter:
            splits = splitter.split_text(content)
        else:
            # Manual chunking fallback
            splits = [content[i:i + settings.chunk_size]
                      for i in range(0, len(content), settings.chunk_size - settings.chunk_overlap)]

        for i, chunk in enumerate(splits):
            chunk_id = hashlib.md5(f"{doc.get('url','')}_chunk_{i}".encode()).hexdigest()
            chunks.append({
                "id":   chunk_id,
                "text": chunk,
                "metadata": {
                    "url":             doc.get("url", ""),
                    "title":           doc.get("title", ""),
                    "source_type":     doc.get("source_type", "web"),
                    "timestamp":       doc.get("timestamp", ""),
                    "relevance_score": doc.get("relevance_score", 0.5),
                    "chunk_index":     i,
                },
            })

    log.info("join_embed.chunks", count=len(chunks))

    embeddings_meta: list[dict] = []
    if chunks:
        try:
            from memory.vector_store import get_vector_store
            vs = get_vector_store()
            vs.upsert_chunks(chunks)
            embeddings_meta = [{"id": c["id"], "source": c["metadata"]["url"]} for c in chunks]
            log.info("join_embed.upserted", count=len(chunks))
        except Exception as exc:
            log.error("join_embed.embed_failed", error=str(exc))
            embeddings_meta = [{"id": c["id"], "source": c["metadata"].get("url", ""), "embedded": False}
                               for c in chunks]

    return {"embeddings": embeddings_meta}
