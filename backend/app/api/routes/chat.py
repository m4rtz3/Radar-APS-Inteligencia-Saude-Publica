from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.hybrid_search import buscar_protocolos_hibrido
from app.services.rag_agent import responder_com_protocolos


router = APIRouter(tags=["chat"])


def _formatar_contexto_municipal(request: ChatRequest) -> str | None:
    parts: list[str] = []
    mc = request.municipio_context
    if mc is not None:
        header = mc.nome or "Município"
        if mc.codigo_ibge:
            header += f" (IBGE {mc.codigo_ibge})"
        if mc.regiao_saude:
            header += f" · Região de Saúde: {mc.regiao_saude}"
        if mc.ano:
            header += f" · Ano base: {mc.ano}"
        parts.append(header)

        metrics: list[str] = []
        if mc.populacao_estimada is not None:
            metrics.append(f"população estimada: {mc.populacao_estimada}")
        if mc.qtd_ubs is not None:
            metrics.append(f"UBS ativas: {mc.qtd_ubs}")
            if mc.populacao_estimada:
                ubs_por_10k = (mc.qtd_ubs * 10000.0) / mc.populacao_estimada
                metrics.append(f"UBS/10 mil hab.: {ubs_por_10k:.2f}")
        if mc.cobertura_esf_pct is not None:
            metrics.append(f"cobertura eSF: {mc.cobertura_esf_pct:.1f}%")
        if mc.total_internacoes_icsap is not None:
            metrics.append(f"total ICSAP: {mc.total_internacoes_icsap}")
        if mc.taxa_icsap_100k is not None:
            metrics.append(f"taxa ICSAP/100 mil: {mc.taxa_icsap_100k:.1f}")
        if mc.indice_vulnerabilidade is not None:
            metrics.append(f"índice de vulnerabilidade: {mc.indice_vulnerabilidade:.2f}")
        if metrics:
            parts.append("Indicadores: " + "; ".join(metrics))

        ranked_groups = sorted(
            ((k, v) for k, v in mc.internacoes_icsap_por_grupo.items() if v > 0),
            key=lambda item: item[1],
            reverse=True,
        )[:5]
        if ranked_groups:
            grupos_str = ", ".join(f"{grupo.replace('_', ' ')} ({qtd})" for grupo, qtd in ranked_groups)
            parts.append(f"Principais grupos ICSAP: {grupos_str}")

    if request.context:
        parts.append(f"Resumo adicional: {request.context.strip()}")

    return "\n".join(parts) if parts else None


def _efetivar_search_terms(request: ChatRequest) -> list[str]:
    if request.search_terms:
        return request.search_terms
    mc = request.municipio_context
    if not mc or not mc.internacoes_icsap_por_grupo:
        return []
    top_groups = sorted(
        ((k, v) for k, v in mc.internacoes_icsap_por_grupo.items() if v > 0),
        key=lambda item: item[1],
        reverse=True,
    )[:3]
    return [grupo.replace("_", " ") for grupo, _ in top_groups]


@router.post("/protocolos", response_model=ChatResponse)
async def consultar_protocolos(
    request: ChatRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ChatResponse:
    search_terms = _efetivar_search_terms(request)
    merged_context = _formatar_contexto_municipal(request)
    chunks = await buscar_protocolos_hibrido(
        request.query,
        top_k=request.top_k,
        session=session,
        search_terms=search_terms,
    )
    return await responder_com_protocolos(
        request.query,
        chunks,
        context=merged_context,
        history=[item.model_dump() for item in request.history],
    )