"""Extract protocol PDFs, chunk their text, and generate text embeddings."""

from __future__ import annotations

import hashlib
import os
import random
import re
import time
import uuid
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import pymupdf as fitz
from dotenv import load_dotenv
from google import genai
from google.genai import types


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PIPELINE_DIR = PROJECT_ROOT / "data-pipeline"
RAW_DIR = PIPELINE_DIR / "raw" / "protocolos"
PROCESSED_DIR = PIPELINE_DIR / "processed"
DOCUMENTS_PARQUET = PROCESSED_DIR / "documentos_clinicos.parquet"
CHUNKS_PARQUET = PROCESSED_DIR / "protocolo_chunks.parquet"

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSION = 768
CHUNK_SIZE = 4800
CHUNK_OVERLAP = 300
EMBEDDING_BATCH_SIZE = 7
EMBEDDING_BATCH_INTERVAL_SECONDS = 31
MAX_EMBEDDING_ATTEMPTS = 6
RETRY_BASE_SECONDS = 2.0
DOCUMENT_NAMESPACE = uuid.UUID("c26e2eb3-3ce1-4a14-8f76-e310772bfdf5")


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as pdf_file:
        for block in iter(lambda: pdf_file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _is_section_title(text: str, spans: list[dict[str, Any]]) -> bool:
    stripped = text.strip()
    if not stripped or len(stripped) > 120 or not any(c.isalpha() for c in stripped):
        return False
    if any(span.get("flags", 0) & 16 for span in spans):
        return True
    letters = [char for char in stripped if char.isalpha()]
    return bool(letters) and all(char.isupper() for char in letters)


def _extract_document(
    pdf_path: Path,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    document_uuid = uuid.uuid5(
        DOCUMENT_NAMESPACE,
        f"{pdf_path.resolve()}:{_file_sha256(pdf_path)}",
    )
    with fitz.open(pdf_path) as document:
        metadata = document.metadata or {}
        sections: list[dict[str, Any]] = []
        section_title = None

        for page_number, page in enumerate(document, start=1):
            page_data = page.get_text("dict")
            for block in page_data.get("blocks", []):
                if "lines" not in block:
                    continue
                for line in block["lines"]:
                    spans = line.get("spans", [])
                    text = "".join(span.get("text", "") for span in spans).strip()
                    if not text:
                        continue
                    if _is_section_title(text, spans):
                        section_title = text
                    sections.append(
                        {
                            "text": text,
                            "page": page_number,
                            "section": section_title,
                        }
                    )

        document_record = {
            "id": str(document_uuid),
            "titulo": (metadata.get("title") or "").strip() or pdf_path.stem,
            "orgao_emissor": (metadata.get("author") or "").strip() or None,
            "ano_publicacao": _publication_year(pdf_path, metadata),
            "url_fonte": None,
        }

    return document_record, sections


def _publication_year(pdf_path: Path, metadata: dict[str, Any]) -> int | None:
    candidates = (pdf_path.name, metadata.get("creationDate", ""))
    for candidate in candidates:
        match = re.search(r"(?:19|20)\d{2}", str(candidate))
        if match:
            return int(match.group())
    return None


def _make_chunks(
    document_id: str,
    sections: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    text_parts: list[str] = []
    ranges: list[dict[str, Any]] = []
    position = 0
    previous_page = None

    for item in sections:
        if previous_page is not None and item["page"] != previous_page:
            text_parts.append("\n")
            position += 1
        line = item["text"] + "\n"
        start = position
        text_parts.append(line)
        position += len(line)
        ranges.append(
            {
                "start": start,
                "end": position,
                "page": item["page"],
                "section": item["section"],
            }
        )
        previous_page = item["page"]

    full_text = "".join(text_parts)
    if not full_text.strip():
        return []

    chunks = []
    start = 0
    chunk_number = 0
    while start < len(full_text):
        end = min(start + CHUNK_SIZE, len(full_text))
        if end < len(full_text):
            whitespace = full_text.rfind(" ", start + CHUNK_SIZE // 2, end)
            newline = full_text.rfind("\n", start + CHUNK_SIZE // 2, end)
            boundary = max(whitespace, newline)
            if boundary > start:
                end = boundary

        content = full_text[start:end].strip()
        if content:
            matching_ranges = [
                segment
                for segment in ranges
                if segment["start"] < end and segment["end"] > start
            ]
            if not matching_ranges:
                raise ValueError(
                    f"Não foi possível determinar páginas do chunk "
                    f"{chunk_number} do documento {document_id}."
                )
            active_sections = [
                segment["section"]
                for segment in ranges
                if segment["start"] <= start and segment["section"]
            ]
            section_title = (
                active_sections[-1]
                if active_sections
                else next(
                    (
                        segment["section"]
                        for segment in matching_ranges
                        if segment["section"]
                    ),
                    None,
                )
            )
            chunk_id = uuid.uuid5(
                uuid.UUID(document_id),
                f"chunk:{chunk_number}:{content}",
            )
            chunks.append(
                {
                    "id": str(chunk_id),
                    "documento_id": document_id,
                    "conteudo": content,
                    "capitulo_secao": section_title,
                    "pagina_inicial": min(s["page"] for s in matching_ranges),
                    "pagina_final": max(s["page"] for s in matching_ranges),
                }
            )
            chunk_number += 1

        if end >= len(full_text):
            break
        next_start = end - CHUNK_OVERLAP
        if next_start <= start:
            raise ValueError("O cálculo do overlap não avançou o chunk.")
        start = next_start

    return chunks


def _is_rate_limit_error(error: Exception) -> bool:
    status_code = getattr(error, "status_code", None)
    if status_code is None:
        status_code = getattr(getattr(error, "response", None), "status_code", None)
    error_code = str(getattr(error, "code", "")).upper()
    message = str(error).upper()
    return str(status_code) == "429" or "RESOURCE_EXHAUSTED" in error_code or (
        "RESOURCE_EXHAUSTED" in message
    )


def _is_daily_quota_error(error: Exception) -> bool:
    message = str(error).lower()
    return "per day" in message and "limit exceeded" in message


def _retry_delay_seconds(error: Exception, attempt: int) -> float:
    match = re.search(
        r"retry in\s+(\d+(?:\.\d+)?)s",
        str(error),
        flags=re.IGNORECASE,
    )
    if match:
        return float(match.group(1)) + 1

    return (
        RETRY_BASE_SECONDS * (2 ** (attempt - 1))
        + random.uniform(0, RETRY_BASE_SECONDS)
    )


def _embed_batch(client: genai.Client, texts: list[str]) -> list[list[float]]:
    for attempt in range(1, MAX_EMBEDDING_ATTEMPTS + 1):
        try:
            response = client.models.embed_content(
                model=EMBEDDING_MODEL,
                contents=texts,
                config=types.EmbedContentConfig(
                    task_type="RETRIEVAL_DOCUMENT",
                    output_dimensionality=EMBEDDING_DIMENSION,
                ),
            )
            embeddings = [
                list(embedding.values or [])
                for embedding in (response.embeddings or [])
            ]
            if len(embeddings) != len(texts):
                raise RuntimeError(
                    "A API retornou quantidade de embeddings diferente "
                    "da quantidade de textos enviados."
                )
            if any(len(embedding) != EMBEDDING_DIMENSION for embedding in embeddings):
                raise RuntimeError(
                    f"A API retornou embedding com dimensão diferente "
                    f"de {EMBEDDING_DIMENSION}."
                )
            return embeddings
        except Exception as error:
            if (
                _is_daily_quota_error(error)
                or not _is_rate_limit_error(error)
                or attempt == MAX_EMBEDDING_ATTEMPTS
            ):
                raise
            delay = _retry_delay_seconds(error, attempt)
            print(
                f"Rate limit do serviço de embeddings; nova tentativa "
                f"{attempt + 1}/{MAX_EMBEDDING_ATTEMPTS} em {delay:.1f}s."
            )
            time.sleep(delay)

    raise RuntimeError("Não foi possível gerar embeddings após as tentativas.")


def _save_parquet(
    documents: list[dict[str, Any]],
    chunks: list[dict[str, Any]],
) -> None:
    if not documents or not chunks:
        raise ValueError("Não há documentos/chunks extraídos para salvar.")

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    documents_frame = pd.DataFrame(
        documents,
        columns=("id", "titulo", "orgao_emissor", "ano_publicacao", "url_fonte"),
    )
    chunks_frame = pd.DataFrame(
        chunks,
        columns=(
            "id",
            "documento_id",
            "conteudo",
            "capitulo_secao",
            "pagina_inicial",
            "pagina_final",
            "embedding",
        ),
    )

    with duckdb.connect() as connection:
        connection.register("documents_frame", documents_frame)
        connection.register("chunks_frame", chunks_frame)
        connection.execute(
            "COPY documents_frame TO ? (FORMAT PARQUET, COMPRESSION ZSTD)",
            [str(DOCUMENTS_PARQUET)],
        )
        connection.execute(
            "COPY chunks_frame TO ? (FORMAT PARQUET, COMPRESSION ZSTD)",
            [str(CHUNKS_PARQUET)],
        )


def main() -> None:
    load_dotenv(PROJECT_ROOT / ".env")
    if not os.getenv("GEMINI_API_KEY") and not os.getenv("GOOGLE_API_KEY"):
        raise RuntimeError(
            "Defina GEMINI_API_KEY (ou GOOGLE_API_KEY) no ambiente ou no .env."
        )

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    pdf_paths = sorted(
        path
        for path in RAW_DIR.iterdir()
        if path.is_file() and path.suffix.lower() == ".pdf"
    )
    if not pdf_paths:
        raise FileNotFoundError(
            f"Nenhum PDF encontrado em {RAW_DIR}. "
            "Coloque os protocolos nessa pasta e execute novamente."
        )

    documents = []
    chunks = []
    for pdf_path in pdf_paths:
        print(f"Extraindo {pdf_path.name}...")
        document_record, page_sections = _extract_document(pdf_path)
        document_chunks = _make_chunks(document_record["id"], page_sections)
        if not document_chunks:
            raise ValueError(f"O PDF {pdf_path.name} não contém texto extraível.")
        documents.append(document_record)
        chunks.extend(document_chunks)

    with genai.Client() as client:
        for offset in range(0, len(chunks), EMBEDDING_BATCH_SIZE):
            batch = chunks[offset : offset + EMBEDDING_BATCH_SIZE]
            embeddings = _embed_batch(
                client,
                [chunk["conteudo"] for chunk in batch],
            )
            for chunk, embedding in zip(batch, embeddings):
                chunk["embedding"] = embedding
            print(
                f"Embeddings: {min(offset + len(batch), len(chunks))}/"
                f"{len(chunks)}"
            )
            if offset + len(batch) < len(chunks):
                print(
                    "Aguardando "
                    f"{EMBEDDING_BATCH_INTERVAL_SECONDS}s antes do próximo lote "
                    "para respeitar a cota de tokens por minuto."
                )
                time.sleep(EMBEDDING_BATCH_INTERVAL_SECONDS)

    _save_parquet(documents, chunks)
    print(
        f"Concluído: {len(documents)} documentos e {len(chunks)} chunks. "
        f"Saída em {PROCESSED_DIR}."
    )


if __name__ == "__main__":
    main()
