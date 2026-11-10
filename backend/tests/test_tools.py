"""工具调用（Function Calling）的测试。

上游用 MockTransport 顶替；关键要验证的是"工具结果有没有回传"，
而不只是"最终答案对不对"。
"""

import asyncio
import json

import httpx

from app.schemas import ChatMessage, ChatRequest
from app.services.chat import complete_chat_with_tools


def _request() -> ChatRequest:
    return ChatRequest(
        messages=[ChatMessage(role="user", content="现在几点？")],
        api_key="test-key",
    )


def _tool_call_response(name: str = "get_current_time") -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {"name": name, "arguments": "{}"},
                            }
                        ],
                    }
                }
            ]
        },
    )


def _answer_response(text: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"message": {"role": "assistant", "content": text}}]},
    )


def test_returns_answer_directly_when_model_does_not_call_tool():
    def handler(request: httpx.Request) -> httpx.Response:
        return _answer_response("不需要工具也能回答")

    async def run():
        return await complete_chat_with_tools(
            "test-rid", _request(), transport=httpx.MockTransport(handler)
        )

    result = asyncio.run(run())

    assert result.error is None
    assert result.completion.content == "不需要工具也能回答"
    assert result.tool_calls == []


def test_executes_tool_and_sends_result_back_to_model():
    calls = {"n": 0}
    tool_result_seen = {"found": False}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        body = json.loads(request.content)

        # 验证：第二次请求里必须带着 role="tool" 的工具结果
        if any(m.get("role") == "tool" for m in body["messages"]):
            tool_result_seen["found"] = True

        if calls["n"] == 1:
            return _tool_call_response()

        return _answer_response("现在是 2026-11-05 00:00:00 星期四")

    async def run():
        return await complete_chat_with_tools(
            "test-rid", _request(), transport=httpx.MockTransport(handler)
        )

    result = asyncio.run(run())

    assert result.error is None
    assert result.completion.content.startswith("现在是")
    # 确实请求了两次：要工具 → 执行 → 再请求
    assert calls["n"] == 2
    # 工具结果真的回传了
    assert tool_result_seen["found"] is True
    # 调用记录完整
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0]["name"] == "get_current_time"
    assert result.tool_calls[0]["result"]  # 有时间字符串


def test_stops_after_max_rounds_when_model_keeps_asking_for_tools():
    def handler(request: httpx.Request) -> httpx.Response:
        # 永远要工具 → 必须被轮数上限截断，不能死循环
        return _tool_call_response()

    async def run():
        return await complete_chat_with_tools(
            "test-rid", _request(), transport=httpx.MockTransport(handler)
        )

    result = asyncio.run(run())

    assert result.error is not None
    assert "超过" in result.error
    assert len(result.tool_calls) == 3  # MAX_TOOL_ROUNDS


def test_tools_persists_user_and_assistant_messages(monkeypatch):
    """工具调用也是非流式，必须落库，否则刷新后回答会消失。"""
    persisted = []

    async def fake_persist(rid, conversation_id, role, content, model, status):
        persisted.append((conversation_id, role, content))

    monkeypatch.setattr("app.services.chat._persist", fake_persist)

    req = ChatRequest(
        messages=[ChatMessage(role="user", content="现在几点？")],
        api_key="test-key",
        conversation_id=43,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return _answer_response("现在是 12:00")

    async def run():
        return await complete_chat_with_tools(
            "test-rid", req, transport=httpx.MockTransport(handler)
        )

    result = asyncio.run(run())

    assert result.error is None
    assert (43, "user", "现在几点？") in persisted
    assert (43, "assistant", "现在是 12:00") in persisted
