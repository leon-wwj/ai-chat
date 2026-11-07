"""知识库接口：上传 / 列表 / 删除 / 检索。"""

from fastapi import APIRouter, HTTPException

from app.schemas import DocumentIn, DocumentOut, SearchIn, SearchHit
from app.services import knowledge

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


@router.post("/documents", response_model=DocumentOut, status_code=201)
async def add_document(payload: DocumentIn):
    try:
        return knowledge.add_document(payload.title, payload.content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        # 比如没配 SILICONFLOW_API_KEY
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/documents", response_model=list[DocumentOut])
async def list_documents():
    return knowledge.list_documents()


@router.delete("/documents/{doc_id}", status_code=204)
async def delete_document(doc_id: str):
    knowledge.delete_document(doc_id)


@router.post("/search", response_model=list[SearchHit])
async def search(payload: SearchIn):
    """只做检索、不调 LLM —— 用来验证"能不能找到对应内容"。"""
    try:
        return knowledge.search(payload.question, payload.top_k)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
