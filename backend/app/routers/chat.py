from fastapi import APIRouter
from fastapi.responses import JSONResponse, StreamingResponse

from app.logging_setup import logger
from app.schemas import ChatRequest
from app.services.chat import (
    complete_chat,
    complete_chat_with_rag,
    complete_chat_with_tools,
    stream_chat,
)
from app.utils import new_request_id

router = APIRouter()


@router.post("/chat")
async def chat(req: ChatRequest):
    rid = new_request_id()

    logger.info(
        "req=%s /chat start base_url=%s model=%s stream=%s messages=%d",
        rid, req.base_url, req.model, req.stream, len(req.messages),
    )

    # 知识库问答：先检索再回答（非流式，响应里带 sources）
    if req.use_knowledge:
        result, sources, error = await complete_chat_with_rag(rid, req)
        if error is not None:
            return JSONResponse(status_code=502, content={"error": error})
        return {
            "role": "assistant",
            "content": result.content,
            "model": result.model,
            "sources": sources,
        }

    if req.stream:
        return StreamingResponse(stream_chat(rid, req), media_type="text/plain")

    result, error = await complete_chat(rid, req)
    if error is not None:
        return JSONResponse(status_code=502, content={"error": error})

    return {
        "role": "assistant",
        "content": result.content,
        "model": result.model,
    }


@router.post("/chat/tools")
async def chat_with_tools(req: ChatRequest):
    """带工具调用的对话（非流式）。

    响应里会带上 tool_calls，前端可以据此展示"模型调用了什么工具、结果是什么"。
    """
    rid = new_request_id()

    logger.info(
        "req=%s /chat/tools start base_url=%s model=%s messages=%d",
        rid, req.base_url, req.model, len(req.messages),
    )

    result = await complete_chat_with_tools(rid, req)
    if result.error is not None:
        return JSONResponse(status_code=502, content={"error": result.error})

    return {
        "role": "assistant",
        "content": result.completion.content,
        "model": result.completion.model,
        "tool_calls": result.tool_calls,
    }
