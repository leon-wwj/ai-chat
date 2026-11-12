"""知识库业务：文档 → 分块 → embedding → 存向量库。"""

import uuid

from app.config import RETRIEVE_CANDIDATES, RETRIEVE_TOP_K
from app.logging_setup import logger
from app.rag import embedding, rerank, store


def add_document(title: str, content: str) -> dict:
    """上传一篇文档：切块 + 向量化 + 入库。"""
    doc_id = uuid.uuid4().hex[:12]
    chunks = store.chunk_text(content)

    if not chunks:
        raise ValueError("文档内容为空")

    vectors = embedding.embed_texts(chunks)
    store.add_document(doc_id, title, chunks, vectors)

    logger.info(
        "knowledge add doc_id=%s title=%s chunks=%d", doc_id, title, len(chunks)
    )
    return {"doc_id": doc_id, "title": title, "chunks": len(chunks)}


def list_documents() -> list[dict]:
    return store.list_documents()


def delete_document(doc_id: str) -> None:
    store.delete_document(doc_id)
    logger.info("knowledge delete doc_id=%s", doc_id)


def search(question: str, top_k: int = RETRIEVE_TOP_K) -> list[dict]:
    """两段式检索：向量宽召回 → reranker 精排。

    1. 粗排：用 embedding 相似度取 RETRIEVE_CANDIDATES 条（宽召回，宁多勿漏）
    2. 精排：交给 reranker 按"相关性"重新打分，取前 top_k

    精排失败时降级为粗排结果 —— 检索质量下降，但不能让整个问答挂掉。
    """
    vector = embedding.embed_texts([question])[0]
    candidates = store.query(vector, RETRIEVE_CANDIDATES)

    if not candidates:
        logger.info("knowledge search q=%r 无候选", question[:30])
        return []

    try:
        ranked = rerank.rerank(
            question, [item["text"] for item in candidates], top_n=top_k
        )
    except RuntimeError as exc:
        logger.warning(
            "knowledge search 精排失败，降级为向量顺序: %s", exc
        )
        return candidates[:top_k]

    hits = [candidates[index] for index, _score in ranked]

    logger.info(
        "knowledge search q=%r candidates=%d kept=%d top_score=%.3f",
        question[:30],
        len(candidates),
        len(hits),
        ranked[0][1] if ranked else 0.0,
    )
    return hits
