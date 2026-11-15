"""Provider 层：流式 SSE 解析与超时预算。

上游用 httpx.MockTransport 注入——stream_llm 的 transport 参数就是给测试留的口子。
"""

import asyncio
from collections.abc import Callable

import httpx

from app.providers import deepseek
from app.providers.deepseek import stream_llm

Handler = Callable[[httpx.Request], httpx.Response]


def _sse_response(*events: str) -> httpx.Response:
    body = "".join(f"data: {event}\n\n" for event in events)
    return httpx.Response(200, content=body.encode("utf-8"))


def _stalling_sse_response(*events: str, gap: float, resume_at: int) -> httpx.Response:
    """先立刻吐出前 resume_at 个事件，再空转 gap 秒——模拟两个数据块之间卡住。"""

    class _StallingStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            for index, event in enumerate(events):
                if index == resume_at:
                    await asyncio.sleep(gap)
                yield f"data: {event}\n\n".encode("utf-8")

    return httpx.Response(200, stream=_StallingStream())


class _IdleTimeoutMockTransport(httpx.MockTransport):
    """MockTransport 只回放响应，不会像真实传输层那样执行 read timeout。

    httpcore 在两次读之间超过 read timeout 时抛 httpx.ReadTimeout；这里按同样语义
    补上：用请求 extensions 里的 read 预算包住"读下一块数据"这一步。
    """

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        response = await super().handle_async_request(request)
        read_timeout = request.extensions["timeout"]["read"]
        response.stream = _IdleTimeoutStream(response.stream, read_timeout, request)
        return response


class _IdleTimeoutStream(httpx.AsyncByteStream):
    def __init__(self, stream, read_timeout, request):
        self._stream = stream
        self._read_timeout = read_timeout
        self._request = request

    async def __aiter__(self):
        iterator = self._stream.__aiter__()
        while True:
            try:
                chunk = await asyncio.wait_for(iterator.__anext__(), self._read_timeout)
            except StopAsyncIteration:
                return
            except asyncio.TimeoutError:
                raise httpx.ReadTimeout(
                    f"The read operation timed out (idle > {self._read_timeout}s)",
                    request=self._request,
                ) from None
            yield chunk

    async def aclose(self) -> None:
        await self._stream.aclose()


def _collect(handler: Handler) -> list[str]:
    async def run() -> list[str]:
        chunks: list[str] = []
        async for chunk in stream_llm(
            "test-rid",
            "https://upstream.test/chat/completions",
            {},
            {},
            transport=httpx.MockTransport(handler),
        ):
            chunks.append(chunk)
        return chunks

    return asyncio.run(run())


def test_parses_sse_into_model_marker_and_content():
    def handler(request: httpx.Request) -> httpx.Response:
        return _sse_response(
            '{"model":"test-model","choices":[{"delta":{"content":"你"}}]}',
            '{"choices":[{"delta":{"content":"好"}}]}',
            "[DONE]",
        )

    chunks = _collect(handler)

    assert chunks[0] == "__MODEL__:test-model\n"
    assert "".join(chunks[1:]) == "你好"


def test_yields_error_when_total_budget_exceeded(monkeypatch):
    # 预算设为负数：第一行数据就必然超时，不用真的等 5 分钟。
    monkeypatch.setattr(deepseek, "STREAM_TOTAL_BUDGET_SECONDS", -1)

    def handler(request: httpx.Request) -> httpx.Response:
        return _sse_response(
            '{"choices":[{"delta":{"content":"x"}}]}',
            "[DONE]",
        )

    chunks = _collect(handler)

    assert chunks == ["__ERROR__:生成超时（超过流式总时长预算）"]


def test_idle_timeout_between_chunks_returns_explicit_error(monkeypatch):
    """两个数据块之间空转超过 idle 阈值：必须报超时，不能静默卡住。"""
    # 用可注入的小阈值，不真等 30 秒；stream_llm 读的是模块级 STREAM_TIMEOUT。
    monkeypatch.setattr(
        deepseek,
        "STREAM_TIMEOUT",
        httpx.Timeout(connect=1.0, read=0.2, write=1.0, pool=1.0),
    )
    monkeypatch.setattr(deepseek, "backoff_seconds", lambda attempt: 0)

    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(request)
        return _stalling_sse_response(
            '{"model":"test-model","choices":[{"delta":{"content":"你"}}]}',
            '{"choices":[{"delta":{"content":"好"}}]}',
            "[DONE]",
            gap=1.0,
            resume_at=2,
        )

    async def run() -> list[str]:
        chunks: list[str] = []
        # 整条流再套一层 5s 死线：实现若"静默卡住"，这里失败而不是挂死测试。
        async with asyncio.timeout(5):
            async for chunk in stream_llm(
                "test-rid",
                "https://upstream.test/chat/completions",
                {},
                {},
                transport=_IdleTimeoutMockTransport(handler),
            ):
                chunks.append(chunk)
        return chunks

    chunks = asyncio.run(run())

    assert chunks[:2] == ["__MODEL__:test-model\n", "你"]
    assert chunks[-1].startswith("__ERROR__:")
    assert "timed out" in chunks[-1]
    # 已经吐出内容后不允许重试（重试会重复输出）
    assert len(attempts) == 1


def test_stream_4xx_yields_error_after_one_attempt():
    """流式入口的上游 4xx 同样不重试：一次请求，直接把状态码交出去。"""
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(request)
        return httpx.Response(422, json={"error": {"message": "invalid request"}})

    chunks = _collect(handler)

    assert len(attempts) == 1
    assert chunks == [
        '__ERROR__:LLM 接口返回 422: {"error":{"message":"invalid request"}}'
    ]
