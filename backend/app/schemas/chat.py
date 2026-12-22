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


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=4000)
    context: str | None = Field(default=None, max_length=2000)
    search_terms: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        default_factory=list,
        max_length=5,
    )
    top_k: int = Field(default=5, ge=1, le=20)
