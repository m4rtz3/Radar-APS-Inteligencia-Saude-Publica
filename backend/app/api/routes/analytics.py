from __future__ import annotations

import json
import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db


router = APIRouter(tags=["analytics"])

LATEST_INDICATOR_JOIN = """
LEFT JOIN LATERAL (
    SELECT
        ano,
        qtd_ubs,
        cobertura_esf_pct,
        total_internacoes_icsap,
        internacoes_hipertensao,
        internacoes_diabetes,
        internacoes_icsap_por_grupo,
        taxa_icsap_100k,
        indice_vulnerabilidade
    FROM indicadores_aps
    WHERE codigo_ibge = m.codigo_ibge
    ORDER BY ano DESC NULLS LAST, id DESC
    LIMIT 1
) i ON TRUE
"""

MUNICIPALITY_QUERY = text(
    f"""
    SELECT
        m.codigo_ibge,
        m.nome,
        m.regiao_saude,
        m.populacao_estimada,
        m.geojson,
        i.ano,
        i.qtd_ubs,
        i.cobertura_esf_pct,
        i.total_internacoes_icsap,
        i.internacoes_hipertensao,
        i.internacoes_diabetes,
        i.internacoes_icsap_por_grupo,
        i.taxa_icsap_100k,
        i.indice_vulnerabilidade
    FROM municipios m
    {LATEST_INDICATOR_JOIN}
    WHERE m.codigo_ibge = :codigo_ibge
    """
)

MAP_QUERY = text(
    f"""
    SELECT
        m.codigo_ibge,
        m.nome,
        m.regiao_saude,
        m.populacao_estimada,
        m.geojson,
        i.ano,
        i.qtd_ubs,
        i.cobertura_esf_pct,
        i.total_internacoes_icsap,
        i.internacoes_hipertensao,
        i.internacoes_diabetes,
        i.internacoes_icsap_por_grupo,
        i.taxa_icsap_100k,
        i.indice_vulnerabilidade
    FROM municipios m
    {LATEST_INDICATOR_JOIN}
    ORDER BY m.nome
    """
)


def _row_dict(row: Any) -> dict[str, Any]:
    result = dict(row)
    geometry = result.get("geojson")
    if isinstance(geometry, str):
        try:
            result["geojson"] = json.loads(geometry)
        except json.JSONDecodeError as error:
            raise ValueError(
                f"GeoJSON inválido para o município {result.get('codigo_ibge')}."
            ) from error
    return result


@router.get("/mapa")
async def obter_mapa(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    result = await session.execute(MAP_QUERY)
    features = []
    for row in result.mappings().all():
        municipality = _row_dict(row)
        geometry = municipality.pop("geojson")
        municipality.pop("codigo_ibge", None)
        features.append(
            {
                "type": "Feature",
                "geometry": geometry,
                "properties": {
                    "codigo_ibge": row["codigo_ibge"],
                    **municipality,
                },
            }
        )
    return {
        "type": "FeatureCollection",
        "features": features,
    }


@router.get("/municipio/{codigo_ibge}")
async def obter_municipio(
    codigo_ibge: Annotated[
        str,
        Path(min_length=6, max_length=6, pattern=r"^\d{6}$"),
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    result = await session.execute(
        MUNICIPALITY_QUERY,
        {"codigo_ibge": codigo_ibge},
    )
    row = result.mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Município não encontrado.")
    return _row_dict(row)
