from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class CitacaoProtocolo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    documento: str
    capitulo: str | None
    pagina: str
    trecho_literal: str


class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resposta: str
    encontrou_embasamento: bool
    nivel_confianca: Literal["baixo", "medio", "alto"]
    citacoes: list[CitacaoProtocolo]
    aviso_clinico: str


class MunicipioContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    codigo_ibge: str | None = Field(default=None, pattern=r"^\d{6}$")
    nome: str | None = Field(default=None, max_length=120)
    regiao_saude: str | None = Field(default=None, max_length=120)
    populacao_estimada: int | None = Field(default=None, ge=0)
    ano: int | None = Field(default=None, ge=1990, le=2100)
    qtd_ubs: int | None = Field(default=None, ge=0)
    cobertura_esf_pct: float | None = Field(default=None, ge=0, le=100)
    total_internacoes_icsap: int | None = Field(default=None, ge=0)
    taxa_icsap_100k: float | None = Field(default=None, ge=0)
    indice_vulnerabilidade: float | None = Field(default=None, ge=0, le=1)
    internacoes_icsap_por_grupo: dict[str, int] = Field(default_factory=dict)


class ChatHistoryMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=4000)
    context: str | None = Field(default=None, max_length=2000)
    municipio_context: MunicipioContext | None = None
    history: list[ChatHistoryMessage] = Field(default_factory=list, max_length=6)
    search_terms: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        default_factory=list,
        max_length=5,
    )
    top_k: int = Field(default=5, ge=1, le=20)