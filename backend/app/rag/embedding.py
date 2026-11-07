"""Embedding：调硅基流动把文字变成向量（OpenAI 兼容的 /v1/embeddings）。"""

import httpx

from app.config import (
    SILICONFLOW_API_KEY,
    SILICONFLOW_BASE_URL,
    SILICONFLOW_EMBED_MODEL,
)
from app.logging_setup import logger

# 一次最多发多少条：请求体别太大，也避免单次失败影响太多
EMBED_BATCH_SIZE = 32


def embed_texts(texts: list[str]) -> list[list[float]]:
    """批量把文本转成向量，返回顺序与输入一致。"""
    if not texts:
        return []

    if not SILICONFLOW_API_KEY:
        raise RuntimeError("未配置 SILICONFLOW_API_KEY（请写到 backend/.env）")

    vectors: list[list[float]] = []

    for start in range(0, len(texts), EMBED_BATCH_SIZE):
        batch = texts[start : start + EMBED_BATCH_SIZE]

        resp = httpx.post(
            f"{SILICONFLOW_BASE_URL}/embeddings",
            headers={"Authorization": f"Bearer {SILICONFLOW_API_KEY}"},
            json={"model": SILICONFLOW_EMBED_MODEL, "input": batch},
            timeout=60,
        )

        if resp.status_code != 200:
            raise RuntimeError(f"embedding 失败 {resp.status_code}: {resp.text[:300]}")

        data = resp.json()
        # 按 index 排序，保证和输入顺序一致
        items = sorted(data["data"], key=lambda item: item["index"])
        vectors.extend(item["embedding"] for item in items)

        logger.info(
            "embedding batch=%d tokens=%s",
            len(batch),
            (data.get("usage") or {}).get("total_tokens"),
        )

    return vectors
