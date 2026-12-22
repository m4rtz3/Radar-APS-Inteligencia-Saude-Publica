from __future__ import annotations

import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types


PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSION = 768


def _embed_text(text: str) -> list[float]:
    if not os.getenv("GEMINI_API_KEY") and not os.getenv("GOOGLE_API_KEY"):
        raise RuntimeError(
            "Defina GEMINI_API_KEY (ou GOOGLE_API_KEY) para gerar embeddings."
        )
    with genai.Client() as client:
        response = client.models.embed_content(
            model=EMBEDDING_MODEL,
            contents=text,
            config=types.EmbedContentConfig(
                task_type="RETRIEVAL_QUERY",
                output_dimensionality=EMBEDDING_DIMENSION,
            ),
        )
    if not response.embeddings or not response.embeddings[0].values:
        raise RuntimeError("O serviço de embeddings retornou uma resposta vazia.")
    embedding = list(response.embeddings[0].values)
    if len(embedding) != EMBEDDING_DIMENSION:
        raise RuntimeError(
            f"Embedding retornado com dimensão {len(embedding)}; "
            f"esperada {EMBEDDING_DIMENSION}."
        )
    return embedding


async def gerar_embedding(text: str) -> list[float]:
    return await asyncio.to_thread(_embed_text, text)
