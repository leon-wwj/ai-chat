"""RAG 检索的测试：粗排 + 精排两段式，以及精排失败时的降级。"""

from app.services import knowledge

CANDIDATES = [
    {"text": "不相关 A：前端状态机", "title": "doc", "doc_id": "d1", "distance": 0.4},
    {"text": "不相关 B：测试覆盖", "title": "doc", "doc_id": "d1", "distance": 0.3},
    {"text": "最相关 C：数据持久化已完成", "title": "doc", "doc_id": "d1", "distance": 0.5},
]


def test_search_reorders_by_rerank_score(monkeypatch):
    """精排必须把 reranker 打分最高的排到第一位，而不是沿用向量顺序。"""
    monkeypatch.setattr(
        "app.services.knowledge.embedding.embed_texts", lambda texts: [[0.1, 0.2]]
    )
    monkeypatch.setattr(
        "app.services.knowledge.store.query", lambda vector, top_k: list(CANDIDATES)
    )
    # reranker 认为第 2 条最相关（向量顺序里它排最后）
    monkeypatch.setattr(
        "app.services.knowledge.rerank.rerank",
        lambda query, documents, top_n=5: [(2, 0.95), (0, 0.02)],
    )

    hits = knowledge.search("数据持久化做完了吗", top_k=2)

    assert [h["text"] for h in hits] == [
        "最相关 C：数据持久化已完成",
        "不相关 A：前端状态机",
    ]


def test_search_falls_back_to_vector_order_when_rerank_fails(monkeypatch):
    """精排挂了要降级成向量顺序，不能让整个问答失败。"""
    monkeypatch.setattr(
        "app.services.knowledge.embedding.embed_texts", lambda texts: [[0.1, 0.2]]
    )
    monkeypatch.setattr(
        "app.services.knowledge.store.query", lambda vector, top_k: list(CANDIDATES)
    )

    def boom(query, documents, top_n=5):
        raise RuntimeError("rerank 失败 503")

    monkeypatch.setattr("app.services.knowledge.rerank.rerank", boom)

    hits = knowledge.search("数据持久化做完了吗", top_k=2)

    # 降级：保持向量召回的原始顺序
    assert [h["text"] for h in hits] == [
        "不相关 A：前端状态机",
        "不相关 B：测试覆盖",
    ]


def test_search_returns_empty_when_no_candidates(monkeypatch):
    monkeypatch.setattr(
        "app.services.knowledge.embedding.embed_texts", lambda texts: [[0.1, 0.2]]
    )
    monkeypatch.setattr(
        "app.services.knowledge.store.query", lambda vector, top_k: []
    )

    assert knowledge.search("随便问点什么") == []
