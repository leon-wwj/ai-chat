"""聊天业务：组装上游请求、调用上游、解析响应。

不碰 FastAPI 的 Response 类型，也不决定 HTTP 状态码——那是 routers 的职责。
成功返回业务结果，失败返回 (None, 错误描述)。
"""

import asyncio
import json
import time
from dataclasses import dataclass

import httpx

from app.config import TIMEOUT_SECONDS
from app.db.database import SessionLocal
from app.logging_setup import logger
from app.providers.deepseek import (
    auth_headers,
    build_chat_payload,
    chat_completions_url,
    models_url,
    request_with_retry,
    stream_llm,
)
from app.schemas import ChatMessage, ChatRequest, ModelsRequest
from app.services import conversation, knowledge
from app.tools import TOOL_SPECS, execute_tool

RAG_SYSTEM_PROMPT = """你是一个技术文档助手。请严格基于下面提供的资料回答用户问题。

规则：
1. 只用资料里的信息回答；资料里没有的，直接说"资料中没有提到"，不要编造。
2. 引用资料时在句末标注编号，例如 [1]、[2]。
3. 回答简洁、准确。

【资料】
{context}
"""


@dataclass
class ChatCompletion:
    content: str
    model: str


async def complete_chat(
    rid: str,
    req: ChatRequest,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[ChatCompletion | None, str | None]:
    url = chat_completions_url(req.base_url)
    headers = auth_headers(req.api_key)
    payload = build_chat_payload(
        req.model, [m.model_dump() for m in req.messages], stream=False
    )

    started = time.perf_counter()
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as client:
        resp, error = await request_with_retry(rid, client, "POST", url, headers, payload)
    elapsed_ms = (time.perf_counter() - started) * 1000

    if resp is None:
        logger.error(
            "req=%s /chat upstream unreachable elapsed=%.0fms error=%s",
            rid, elapsed_ms, error,
        )
        return None, f"连接 LLM 服务失败: {error}"

    if resp.status_code != 200:
        logger.error(
            "req=%s /chat upstream status=%d elapsed=%.0fms body=%s",
            rid, resp.status_code, elapsed_ms, resp.text[:200],
        )
        return None, f"LLM 接口返回 {resp.status_code}: {resp.text[:500]}"

    try:
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, ValueError) as exc:
        logger.error(
            "req=%s /chat malformed response elapsed=%.0fms error=%r",
            rid, elapsed_ms, exc,
        )
        return None, f"LLM 响应格式异常: {exc}"

    model = data.get("model") or req.model
    content_len = len(content) if isinstance(content, str) else 0
    logger.info(
        "req=%s /chat ok model=%s chars=%d elapsed=%.0fms",
        rid, model, content_len, elapsed_ms,
    )
    return ChatCompletion(content=content, model=model), None


async def _persist(
    rid: str,
    conversation_id: int,
    role: str,
    content: str,
    model: str | None,
    status: str,
) -> None:
    """落库是副作用，失败只记日志——不能因为存不下就把已经发出的内容毁掉。"""
    try:
        async with SessionLocal() as session:
            await conversation.add_message(
                session, conversation_id, role, content, model, status
            )
    except Exception as exc:
        logger.error("req=%s persist failed role=%s error=%r", rid, role, exc)


# 后台任务必须留引用，否则可能被 GC 回收（Python 3.12 会警告）
_background_tasks: set[asyncio.Task] = set()


async def _persist_exchange(
    rid: str, req: ChatRequest, result: ChatCompletion | None
) -> None:
    """非流式路径的落库：本轮的用户消息 + 助手回复。

    和流式的区别：非流式请求结束时请求还活着，所以这里直接 await 是安全的；
    流式必须在收尾处用后台任务（见 stream_chat）。
    """
    if not req.conversation_id:
        return

    last_user = next((m for m in reversed(req.messages) if m.role == "user"), None)
    if last_user:
        await _persist(
            rid, req.conversation_id, "user", last_user.content, None, "complete"
        )

    if result is not None:
        await _persist(
            rid, req.conversation_id, "assistant", result.content, result.model, "complete"
        )


def _spawn(coro) -> None:
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


async def stream_chat(rid: str, req: ChatRequest):
    """流式转发，并按 req.conversation_id 落库。

    客户端点"停止"时后端不一定立刻知道（要等写入失败或连接被检测到断开），
    所以助手回复的落库放在生成器收尾处：正常结束 = complete，
    被取消/关闭 = interrupted（保留已经生成的部分），上游报错 = error。
    """
    url = chat_completions_url(req.base_url)
    headers = auth_headers(req.api_key)
    payload = build_chat_payload(
        req.model, [m.model_dump() for m in req.messages], stream=True
    )

    collected: list[str] = []
    real_model: str | None = None
    status = "complete"

    if req.conversation_id:
        # 本轮新增的用户输入 = 最后一条 user 消息
        last_user = next(
            (m for m in reversed(req.messages) if m.role == "user"), None
        )
        if last_user:
            await _persist(
                rid, req.conversation_id, "user", last_user.content, None, "complete"
            )

    try:
        async for chunk in stream_llm(rid, url, headers, payload):
            if chunk.startswith("__MODEL__:"):
                real_model = chunk[len("__MODEL__:"):].strip()
            elif chunk.startswith("__ERROR__:"):
                status = "error"
            else:
                collected.append(chunk)
            yield chunk
    except (asyncio.CancelledError, GeneratorExit):
        status = "interrupted"
        raise
    finally:
        if req.conversation_id and collected:
            # 流式收尾时请求任务已被取消，直接 await 写库会被 CancelledError 打断
            # （实测基本必失败），所以扔到后台任务里执行——
            # Uvicorn 的事件循环是长驻的，任务能跑完。
            _spawn(
                _persist(
                    rid,
                    req.conversation_id,
                    "assistant",
                    "".join(collected),
                    real_model,
                    status,
                )
            )


MAX_TOOL_ROUNDS = 3


@dataclass
class ToolChatResult:
    completion: ChatCompletion | None
    # 每轮调用记录：[{name, arguments, result}]，方便前端展示"调用了什么工具"
    tool_calls: list[dict]
    error: str | None


async def complete_chat_with_tools(
    rid: str,
    req: ChatRequest,
    transport: httpx.AsyncBaseTransport | None = None,
) -> ToolChatResult:
    """带工具调用的对话（非流式）。

    流程：请求带 tools → 模型可能返回 tool_calls → 执行工具 →
    把结果作为 role:"tool" 的消息回传 → 再请求，直到模型给出最终答案。
    最多 3 轮，防止模型反复要工具导致死循环。
    """
    url = chat_completions_url(req.base_url)
    headers = auth_headers(req.api_key)

    # 工作副本：会随着工具结果增长
    messages = [m.model_dump() for m in req.messages]
    tool_log: list[dict] = []

    for round_no in range(1, MAX_TOOL_ROUNDS + 1):
        payload = {
            "model": req.model,
            "messages": messages,
            "tools": TOOL_SPECS,
            "stream": False,
        }

        started = time.perf_counter()
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as client:
            resp, error = await request_with_retry(rid, client, "POST", url, headers, payload)
        elapsed_ms = (time.perf_counter() - started) * 1000

        if resp is None:
            logger.error("req=%s /chat/tools upstream unreachable error=%s", rid, error)
            return ToolChatResult(None, tool_log, f"连接 LLM 服务失败: {error}")

        if resp.status_code != 200:
            logger.error("req=%s /chat/tools upstream status=%d", rid, resp.status_code)
            return ToolChatResult(
                None, tool_log, f"LLM 接口返回 {resp.status_code}: {resp.text[:500]}"
            )

        try:
            data = resp.json()
            message = data["choices"][0]["message"]
        except (KeyError, IndexError, ValueError) as exc:
            logger.error("req=%s /chat/tools malformed response error=%r", rid, exc)
            return ToolChatResult(None, tool_log, f"LLM 响应格式异常: {exc}")

        calls = message.get("tool_calls") or []

        if not calls:
            # 模型直接给了答案
            model = data.get("model") or req.model
            completion = ChatCompletion(content=message.get("content") or "", model=model)
            logger.info(
                "req=%s /chat/tools ok rounds=%d tools=%d elapsed=%.0fms",
                rid, round_no, len(tool_log), elapsed_ms,
            )
            # 落库：工具模式也是非流式，请求还活着，直接 await 安全
            await _persist_exchange(rid, req, completion)
            return ToolChatResult(completion, tool_log, None)

        # 模型要调工具：先把这条 assistant 消息（含 tool_calls）放回历史
        messages.append(
            {
                "role": "assistant",
                "content": message.get("content"),
                "tool_calls": calls,
            }
        )

        for call in calls:
            fn = call.get("function") or {}
            name = fn.get("name", "")
            raw_args = fn.get("arguments") or "{}"
            try:
                args = json.loads(raw_args)
            except json.JSONDecodeError:
                args = {}

            result = execute_tool(name, args)
            tool_log.append({"name": name, "arguments": raw_args, "result": result})
            logger.info("req=%s tool call round=%d name=%s result=%s", rid, round_no, name, result)

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id"),
                    "content": result,
                }
            )

    logger.error("req=%s /chat/tools exceeded max rounds=%d", rid, MAX_TOOL_ROUNDS)
    return ToolChatResult(None, tool_log, f"工具调用超过 {MAX_TOOL_ROUNDS} 轮，已终止")


async def complete_chat_with_rag(
    rid: str,
    req: ChatRequest,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[ChatCompletion | None, list[dict], str | None]:
    """知识库问答：检索 → 把资料拼进 system prompt → 调 LLM。

    返回 (结果, 检索到的出处, 错误)。
    """
    question = next(
        (m.content for m in reversed(req.messages) if m.role == "user"), ""
    )
    if not question.strip():
        return None, [], "没有用户问题"

    try:
        hits = knowledge.search(question)
    except RuntimeError as exc:
        return None, [], f"检索失败: {exc}"

    if not hits:
        return None, [], "知识库里还没有文档，请先上传"

    context = "\n\n".join(
        f"[{i + 1}] 《{hit['title']}》\n{hit['text']}" for i, hit in enumerate(hits)
    )
    # 用 replace 而不是 format：资料里可能有 {} 会被 format 当成占位符
    system_prompt = RAG_SYSTEM_PROMPT.replace("{context}", context)

    rag_messages = [ChatMessage(role="system", content=system_prompt)] + [
        m for m in req.messages if m.role != "system"
    ]
    rag_req = req.model_copy(update={"messages": rag_messages, "stream": False})

    logger.info(
        "req=%s rag search q=%r hits=%d", rid, question[:50], len(hits)
    )
    result, error = await complete_chat(rid, rag_req, transport)

    # 落库：RAG 走非流式，请求还活着，直接 await 安全
    await _persist_exchange(rid, req, result)

    return result, hits, error


async def list_models(
    rid: str,
    req: ModelsRequest,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[list[str] | None, str | None]:
    url = models_url(req.base_url)
    headers = {"Authorization": f"Bearer {req.api_key}"}

    started = time.perf_counter()
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as client:
        resp, error = await request_with_retry(rid, client, "GET", url, headers)
    elapsed_ms = (time.perf_counter() - started) * 1000

    if resp is None:
        logger.error(
            "req=%s /models upstream unreachable elapsed=%.0fms error=%s",
            rid, elapsed_ms, error,
        )
        return None, f"连接模型列表服务失败: {error}"

    if resp.status_code != 200:
        logger.error(
            "req=%s /models upstream status=%d elapsed=%.0fms body=%s",
            rid, resp.status_code, elapsed_ms, resp.text[:200],
        )
        return None, f"模型列表接口返回 {resp.status_code}: {resp.text[:500]}"

    try:
        data = resp.json()
        models = [item["id"] for item in data["data"]]
    except (KeyError, TypeError, ValueError) as exc:
        logger.error(
            "req=%s /models malformed response elapsed=%.0fms error=%r",
            rid, elapsed_ms, exc,
        )
        return None, f"模型列表格式异常: {exc}"

    logger.info("req=%s /models ok count=%d elapsed=%.0fms", rid, len(models), elapsed_ms)
    return models, None
