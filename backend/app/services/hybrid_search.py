from __future__ import annotations

import math
from typing import Any

from sqlalchemy import text as sql_text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import session_context
from app.services.embeddings import gerar_embedding


HYBRID_SEARCH_SQL = sql_text(
    """
    WITH vector_ranked AS (
        SELECT
            pc.id,
            pc.documento_id,
            dc.titulo AS documento,
            pc.capitulo_secao AS capitulo,
            pc.pagina_inicial,
            pc.pagina_final,
            pc.conteudo,
            row_number() OVER (
                ORDER BY pc.embedding <=> CAST(:query_vec AS vector)
            ) AS rank_position
        FROM protocolo_chunks pc
        JOIN documentos_clinicos dc ON dc.id = pc.documento_id
        WHERE pc.embedding IS NOT NULL
        ORDER BY pc.embedding <=> CAST(:query_vec AS vector)
        LIMIT :candidate_limit
    ),
    search_queries AS (
        SELECT
            'query'::TEXT AS search_id,
            replace(
                plainto_tsquery('portuguese', :query)::text,
                ' & ',
                ' | '
            )::tsquery AS terms
        UNION ALL
        SELECT
            'topic:' || topic AS search_id,
            plainto_tsquery('portuguese', topic) AS terms
        FROM unnest(CAST(:search_terms AS TEXT[])) AS topics(topic)
    ),
    text_ranked_candidates AS (
        SELECT
            pc.id,
            pc.documento_id,
            dc.titulo AS documento,
            pc.capitulo_secao AS capitulo,
            pc.pagina_inicial,
            pc.pagina_final,
            pc.conteudo,
            search_queries.search_id,
            row_number() OVER (
                PARTITION BY search_queries.search_id
                ORDER BY
                    (COALESCE(pc.capitulo_secao, '') ~* 'refer') ASC,
                    ts_rank_cd(pc.search_vector, search_queries.terms) DESC,
                    pc.id ASC
            ) AS rank_position
        FROM protocolo_chunks pc
        JOIN documentos_clinicos dc ON dc.id = pc.documento_id
        CROSS JOIN search_queries
        WHERE pc.search_vector @@ search_queries.terms
    ),
    text_ranked AS (
        SELECT
            id,
            documento_id,
            documento,
            capitulo,
            pagina_inicial,
            pagina_final,
            conteudo,
            rank_position
        FROM text_ranked_candidates
        WHERE rank_position <= :candidate_limit
    ),
    topic_best AS (
        SELECT DISTINCT id AS topic_id
        FROM text_ranked_candidates
        WHERE search_id LIKE 'topic:%'
          AND rank_position = 1
    ),
    ranked_results AS (
        SELECT id, documento_id, documento, capitulo, pagina_inicial,
               pagina_final, conteudo, rank_position
        FROM vector_ranked
        UNION ALL
        SELECT id, documento_id, documento, capitulo, pagina_inicial,
               pagina_final, conteudo, rank_position
        FROM text_ranked
    ),
    fused_results AS (
        SELECT
            id,
            documento_id,
            documento,
            capitulo,
            pagina_inicial,
            pagina_final,
            conteudo,
            sum(1.0 / (60 + ranked_results.rank_position)) AS rrf_score,
            bool_or(topic_best.topic_id IS NOT NULL) AS is_topic_best
        FROM ranked_results
        LEFT JOIN topic_best ON topic_best.topic_id = ranked_results.id
        GROUP BY
            id,
            documento_id,
            documento,
            capitulo,
            pagina_inicial,
            pagina_final,
            conteudo
    )
    SELECT
        id,
        documento_id,
        documento,
        capitulo,
        pagina_inicial,
        pagina_final,
        conteudo,
        rrf_score + CASE WHEN is_topic_best THEN 0.005 ELSE 0.0 END AS final_score,
        rrf_score
    FROM fused_results
    ORDER BY final_score DESC, rrf_score DESC
    LIMIT :top_k
    """
)


def _vector_literal(vector: list[float]) -> str:
    if len(vector) != 768:
        raise ValueError("A busca híbrida exige embeddings de 768 dimensões.")
    if not all(math.isfinite(value) for value in vector):
        raise ValueError("O embedding da consulta contém valores não finitos.")
    return "[" + ",".join(str(value) for value in vector) + "]"


async def _search(
    query: str,
    top_k: int,
    session: AsyncSession,
    search_terms: list[str],
) -> list[dict[str, Any]]:
    embedding = await gerar_embedding(query)
    result = await session.execute(
        HYBRID_SEARCH_SQL,
        {
            "query_vec": _vector_literal(embedding),
            "query": query,
            "search_terms": search_terms,
            "candidate_limit": max(50, top_k * 5),
            "top_k": top_k,
        },
    )
    return [dict(row) for row in result.mappings().all()]


async def buscar_protocolos_hibrido(
    query: str,
    top_k: int = 5,
    session: AsyncSession | None = None,
    search_terms: list[str] | None = None,
) -> list[dict[str, Any]]:
    normalized_query = query.strip()
    if not normalized_query:
        raise ValueError("A consulta não pode estar vazia.")
    if not 1 <= top_k <= 100:
        raise ValueError("top_k deve estar entre 1 e 100.")

    normalized_search_terms = list(
        dict.fromkeys(
            term.strip()
            for term in search_terms or []
            if term.strip()
        )
    )

    if session is not None:
        return await _search(
            normalized_query,
            top_k,
            session,
            normalized_search_terms,
        )

    async with session_context() as database_session:
        return await _search(
            normalized_query,
            top_k,
            database_session,
            normalized_search_terms,
        )
