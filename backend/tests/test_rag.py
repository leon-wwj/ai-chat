"""RAG 问答的测试：重点验证"检索结果真的进了 prompt"。"""

import asyncio
import json

import httpx

from app.schemas import ChatMessage, ChatRequest
from app.services.chat import complete_chat_with_rag


def _request() -> ChatRequest:
    return ChatRequest(
        messages=[ChatMessage(role="user", content="向量库用的是什么？")],
        api_key="test-key",
        use_knowledge=True,
    )


def test_rag_puts_retrieved_chunks_into_system_prompt(monkeypatch):
    captured = {"body": None}

    # 顶掉真实检索和真实 embedding 调用
    monkeypatch.setattr(
        "app.services.chat.knowledge.search",
        lambda question, top_k=5: [
            {
                "text": "Chroma 是一个嵌入式向量数据库",
                "title": "测试文档",
                "doc_id": "doc-1",
                "distance": 0.12,
            }
        ],
    )

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": "用的是 Chroma [1]"}}]},
        )

    async def run():
        return await complete_chat_with_rag(
            "test-rid", _request(), transport=httpx.MockTransport(handler)
        )

    result, sources, error = asyncio.run(run())

    assert error is None
    assert result.content == "用的是 Chroma [1]"
    assert len(sources) == 1
    assert sources[0]["title"] == "测试文档"

    # 关键断言：检索到的原文和标题必须出现在 system prompt 里
    system_message = captured["body"]["messages"][0]
    assert system_message["role"] == "system"
    assert "Chroma 是一个嵌入式向量数据库" in system_message["content"]
    assert "测试文档" in system_message["content"]


def test_rag_returns_error_when_knowledge_base_is_empty(monkeypatch):
    monkeypatch.setattr(
        "app.services.chat.knowledge.search",
        lambda question, top_k=5: [],
    )

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("不应该调用 LLM —— 知识库为空时直接返回错误")

    async def run():
        return await complete_chat_with_rag(
            "test-rid", _request(), transport=httpx.MockTransport(handler)
        )

    result, sources, error = asyncio.run(run())

    assert result is None
    assert sources == []
    assert error is not None
    assert "知识库" in error


def test_rag_persists_user_and_assistant_messages(monkeypatch):
    """RAG 走非流式，必须和普通聊天一样落库，否则刷新后回答会消失。"""
    persisted = []

    async def fake_persist(rid, conversation_id, role, content, model, status):
        persisted.append((conversation_id, role, content))

    monkeypatch.setattr("app.services.chat._persist", fake_persist)
    monkeypatch.setattr(
        "app.services.chat.knowledge.search",
        lambda question, top_k=5: [
            {"text": "资料原文", "title": "文档", "doc_id": "d1", "distance": 0.1}
        ],
    )

    req = ChatRequest(
        messages=[ChatMessage(role="user", content="问题")],
        api_key="test-key",
        conversation_id=42,
        use_knowledge=True,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": "答案"}}]},
        )

    async def run():
        return await complete_chat_with_rag(
            "test-rid", req, transport=httpx.MockTransport(handler)
        )

    result, _sources, error = asyncio.run(run())

    assert error is None
    assert result.content == "答案"
    # 用户消息和助手回复都要落库，且挂在同一个会话上
    assert (42, "user", "问题") in persisted
    assert (42, "assistant", "答案") in persisted
