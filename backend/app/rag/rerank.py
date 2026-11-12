"""精排（rerank）：把召回的候选交给 reranker 打分，挑出真正相关的。

为什么需要它：向量检索（余弦相似度）算的是"语义相近"，对"问的是 A、
文档讲的是 B"这种相关但不对题的情况区分度很弱（分数都挤在一起）。
reranker 是专门训练的"相关性打分模型"，能把真相关的拉到 0.9+、不相关的压到 0.0x。
"""

import httpx

from app.config import (
    SILICONFLOW_API_KEY,
    SILICONFLOW_BASE_URL,
    SILICONFLOW_RERANK_MODEL,
)
from app.logging_setup import logger


def rerank(
    query: str, documents: list[str], top_n: int = 5
) -> list[tuple[int, float]]:
    """给候选文档打分并排序。

    返回 [(原文索引, 相关性分数)]，按分数从高到低，最多 top_n 条。
    失败时抛 RuntimeError，由调用方决定降级策略（一般是退回向量检索顺序）。
    """
    if not documents:
        return []

    if not SILICONFLOW_API_KEY:
        raise RuntimeError("未配置 SILICONFLOW_API_KEY（请写到 backend/.env）")

    resp = httpx.post(
        f"{SILICONFLOW_BASE_URL}/rerank",
        headers={"Authorization": f"Bearer {SILICONFLOW_API_KEY}"},
        json={
            "model": SILICONFLOW_RERANK_MODEL,
            "query": query,
            "documents": documents,
            "top_n": min(top_n, len(documents)),
        },
        timeout=60,
    )

    if resp.status_code != 200:
        raise RuntimeError(f"rerank 失败 {resp.status_code}: {resp.text[:300]}")

    data = resp.json()
    results = data.get("results") or []

    ranked = [(item["index"], float(item["relevance_score"])) for item in results]
    ranked.sort(key=lambda pair: pair[1], reverse=True)

    tokens = (data.get("meta") or {}).get("tokens") or {}
    logger.info(
        "rerank query=%r candidates=%d kept=%d tokens=%s",
        query[:30],
        len(documents),
        len(ranked),
        tokens.get("input_tokens"),
    )
    return ranked
