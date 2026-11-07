"""Chroma 向量库：文本分块 + 存取 + 相似度检索。

向量由调用方传进来（见 rag/embedding.py），这里只负责存储和查询。
"""

from pathlib import Path

import chromadb

from app.config import CHUNK_OVERLAP, CHUNK_SIZE, RETRIEVE_TOP_K

# 数据目录：backend/data/chroma（持久化，进程重启不丢）
DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "chroma"
COLLECTION_NAME = "documents"

_client = None


def _get_collection():
    """懒加载 Chroma 客户端（进程内只建一次）。"""
    global _client
    if _client is None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(path=str(DATA_DIR))
    return _client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},  # 用余弦相似度
    )


def chunk_text(
    text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP
) -> list[str]:
    """按固定长度切块，块之间留重叠——避免一句话被切在两块里丢上下文。"""
    text = text.strip()
    if not text:
        return []

    chunks: list[str] = []
    step = max(1, size - overlap)

    for start in range(0, len(text), step):
        chunk = text[start : start + size]
        if chunk.strip():
            chunks.append(chunk)
        if start + size >= len(text):
            break

    return chunks


def add_document(
    doc_id: str, title: str, chunks: list[str], vectors: list[list[float]]
) -> int:
    """把一篇文档的所有块写入向量库，返回块数。"""
    collection = _get_collection()
    collection.add(
        ids=[f"{doc_id}::{i}" for i in range(len(chunks))],
        embeddings=vectors,
        documents=chunks,
        metadatas=[
            {"doc_id": doc_id, "title": title, "chunk_index": i}
            for i in range(len(chunks))
        ],
    )
    return len(chunks)


def query(query_vector: list[float], top_k: int = RETRIEVE_TOP_K) -> list[dict]:
    """按向量找最相似的 top_k 个块，带原文和出处。"""
    collection = _get_collection()
    result = collection.query(query_embeddings=[query_vector], n_results=top_k)

    hits: list[dict] = []
    for i, _chunk_id in enumerate(result["ids"][0]):
        meta = (result["metadatas"][0][i] or {}) if result["metadatas"] else {}
        hits.append(
            {
                "text": result["documents"][0][i],
                "title": meta.get("title", ""),
                "doc_id": meta.get("doc_id", ""),
                "distance": result["distances"][0][i] if result["distances"] else None,
            }
        )
    return hits


def list_documents() -> list[dict]:
    """从所有块的 metadata 聚合出文档列表（文档本身不单独存表）。"""
    collection = _get_collection()
    got = collection.get(include=["metadatas"])

    docs: dict[str, dict] = {}
    for meta in got["metadatas"] or []:
        doc_id = (meta or {}).get("doc_id")
        if not doc_id:
            continue
        if doc_id not in docs:
            docs[doc_id] = {"doc_id": doc_id, "title": meta.get("title", ""), "chunks": 0}
        docs[doc_id]["chunks"] += 1

    return list(docs.values())


def delete_document(doc_id: str) -> None:
    """删掉某个文档的所有块。"""
    collection = _get_collection()
    collection.delete(where={"doc_id": doc_id})
