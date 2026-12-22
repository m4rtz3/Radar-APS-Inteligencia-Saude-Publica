from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.hybrid_search import buscar_protocolos_hibrido
from app.services.rag_agent import responder_com_protocolos


router = APIRouter(tags=["chat"])


@router.post("/protocolos", response_model=ChatResponse)
async def consultar_protocolos(
    request: ChatRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ChatResponse:
    chunks = await buscar_protocolos_hibrido(
        request.query,
        top_k=request.top_k,
        session=session,
        search_terms=request.search_terms,
    )
    return await responder_com_protocolos(
        request.query,
        chunks,
        context=request.context,
    )
