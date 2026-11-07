"""知识库业务：文档 → 分块 → embedding → 存向量库。"""

import uuid

from app.logging_setup import logger
from app.rag import embedding, store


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


def search(question: str, top_k: int = 5) -> list[dict]:
    """把问题转成向量，检索最相似的块（用于调试和问答）。"""
    vector = embedding.embed_texts([question])[0]
    hits = store.query(vector, top_k)
    logger.info("knowledge search q=%r top_k=%d hits=%d", question, top_k, len(hits))
    return hits
