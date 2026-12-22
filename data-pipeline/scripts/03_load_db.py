"""Load extracted PDF metadata and vector chunks into PostgreSQL."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any

import duckdb
from dotenv import load_dotenv
from sqlalchemy import create_engine, text


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PIPELINE_DIR = PROJECT_ROOT / "data-pipeline"
PROCESSED_DIR = PIPELINE_DIR / "processed"
MUNICIPALITIES_PARQUET = PROCESSED_DIR / "municipios.parquet"
INDICATORS_PARQUET = PROCESSED_DIR / "indicadores.parquet"
DOCUMENTS_PARQUET = PROCESSED_DIR / "documentos_clinicos.parquet"
CHUNKS_PARQUET = PROCESSED_DIR / "protocolo_chunks.parquet"
BATCH_SIZE = 500


def _read_parquet(path: Path, expected_columns: set[str]) -> list[dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo Parquet não encontrado: {path}")

    with duckdb.connect() as connection:
        relation = connection.execute(
            "SELECT * FROM read_parquet(?)",
            [str(path)],
        )
        columns = {description[0] for description in relation.description}
        missing = expected_columns - columns
        if missing:
            raise ValueError(
                f"{path.name} não contém as colunas obrigatórias: "
                f"{', '.join(sorted(missing))}."
            )
        return [
            dict(zip((description[0] for description in relation.description), row))
            for row in relation.fetchall()
        ]


def _vector_literal(value: Any, row_number: int) -> str:
    if value is None:
        raise ValueError(f"Embedding ausente na linha {row_number}.")
    vector = list(value)
    if len(vector) != 768:
        raise ValueError(
            f"Embedding da linha {row_number} tem dimensão {len(vector)}; "
            "era esperada dimensão 768."
        )
    try:
        numeric_vector = [float(component) for component in vector]
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"Embedding inválido na linha {row_number}."
        ) from error
    if not all(math.isfinite(component) for component in numeric_vector):
        raise ValueError(f"Embedding não finito na linha {row_number}.")
    return "[" + ",".join(str(component) for component in numeric_vector) + "]"


def _load_documents(connection: Any, documents: list[dict[str, Any]]) -> None:
    statement = text(
        """
        INSERT INTO documentos_clinicos
            (id, titulo, orgao_emissor, ano_publicacao, url_fonte)
        VALUES
            (CAST(:id AS UUID), :titulo, :orgao_emissor, :ano_publicacao, :url_fonte)
        ON CONFLICT (id) DO UPDATE SET
            titulo = EXCLUDED.titulo,
            orgao_emissor = EXCLUDED.orgao_emissor,
            ano_publicacao = EXCLUDED.ano_publicacao,
            url_fonte = EXCLUDED.url_fonte
        """
    )
    for offset in range(0, len(documents), BATCH_SIZE):
        connection.execute(statement, documents[offset : offset + BATCH_SIZE])


def _load_chunks(connection: Any, chunks: list[dict[str, Any]]) -> None:
    statement = text(
        """
        INSERT INTO protocolo_chunks
            (id, documento_id, conteudo, capitulo_secao,
             pagina_inicial, pagina_final, embedding)
        VALUES
            (CAST(:id AS UUID), CAST(:documento_id AS UUID), :conteudo,
             :capitulo_secao, :pagina_inicial, :pagina_final,
             CAST(:embedding AS VECTOR))
        ON CONFLICT (id) DO UPDATE SET
            documento_id = EXCLUDED.documento_id,
            conteudo = EXCLUDED.conteudo,
            capitulo_secao = EXCLUDED.capitulo_secao,
            pagina_inicial = EXCLUDED.pagina_inicial,
            pagina_final = EXCLUDED.pagina_final,
            embedding = EXCLUDED.embedding
        """
    )
    for offset in range(0, len(chunks), BATCH_SIZE):
        connection.execute(statement, chunks[offset : offset + BATCH_SIZE])


def _load_municipalities(
    connection: Any,
    municipalities: list[dict[str, Any]],
) -> None:
    statement = text(
        """
        INSERT INTO municipios
            (codigo_ibge, nome, populacao_estimada, geojson)
        VALUES
            (:codigo_ibge, :nome, :populacao_estimada, CAST(:geojson AS JSONB))
        ON CONFLICT (codigo_ibge) DO UPDATE SET
            nome = EXCLUDED.nome,
            populacao_estimada = EXCLUDED.populacao_estimada,
            geojson = EXCLUDED.geojson
        """
    )
    for offset in range(0, len(municipalities), BATCH_SIZE):
        connection.execute(statement, municipalities[offset : offset + BATCH_SIZE])


def _load_indicators(
    connection: Any,
    indicators: list[dict[str, Any]],
) -> None:
    delete_statement = text(
        """
        DELETE FROM indicadores_aps
        WHERE codigo_ibge = :codigo_ibge AND ano = :ano
        """
    )
    insert_statement = text(
        """
        INSERT INTO indicadores_aps
            (codigo_ibge, ano, qtd_ubs, total_internacoes_icsap,
             internacoes_hipertensao, internacoes_diabetes,
             internacoes_icsap_por_grupo, taxa_icsap_100k,
             indice_vulnerabilidade)
        VALUES
            (:codigo_ibge, :ano, :qtd_ubs, :total_internacoes_icsap,
             :internacoes_hipertensao, :internacoes_diabetes,
             CAST(:internacoes_icsap_por_grupo AS JSONB), :taxa_icsap_100k,
             :indice_vulnerabilidade)
        """
    )
    for offset in range(0, len(indicators), BATCH_SIZE):
        batch = indicators[offset : offset + BATCH_SIZE]
        connection.execute(
            delete_statement,
            [
                {"codigo_ibge": row["codigo_ibge"], "ano": row["ano"]}
                for row in batch
            ],
        )
        connection.execute(insert_statement, batch)


def main() -> None:
    load_dotenv(PROJECT_ROOT / ".env")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError(
            "DATABASE_URL não foi definida no ambiente nem no arquivo .env."
        )

    map_paths = (MUNICIPALITIES_PARQUET, INDICATORS_PARQUET)
    document_paths = (DOCUMENTS_PARQUET, CHUNKS_PARQUET)
    map_files_present = [path.is_file() for path in map_paths]
    document_files_present = [path.is_file() for path in document_paths]
    if any(map_files_present) and not all(map_files_present):
        missing = [
            path.name for path, present in zip(map_paths, map_files_present) if not present
        ]
        raise FileNotFoundError(
            f"Faltam arquivos do pipeline municipal: {', '.join(missing)}."
        )
    if any(document_files_present) and not all(document_files_present):
        missing = [
            path.name
            for path, present in zip(document_paths, document_files_present)
            if not present
        ]
        raise FileNotFoundError(
            f"Faltam arquivos dos protocolos: {', '.join(missing)}."
        )
    if not any(map_files_present) and not any(document_files_present):
        raise FileNotFoundError(
            f"Nenhum Parquet para carregar foi encontrado em {PROCESSED_DIR}."
        )

    municipalities: list[dict[str, Any]] = []
    indicators: list[dict[str, Any]] = []
    if all(map_files_present):
        municipalities = _read_parquet(
            MUNICIPALITIES_PARQUET,
            {"codigo_ibge", "nome", "populacao_estimada", "geojson"},
        )
        indicators = _read_parquet(
            INDICATORS_PARQUET,
            {
                "codigo_ibge",
                "ano",
                "qtd_ubs",
                "total_internacoes_icsap",
                "internacoes_hipertensao",
                "internacoes_diabetes",
                "internacoes_icsap_por_grupo",
                "taxa_icsap_100k",
                "indice_vulnerabilidade",
            },
        )
        for row in indicators:
            group_counts = row["internacoes_icsap_por_grupo"]
            if isinstance(group_counts, str):
                group_counts = json.loads(group_counts)
            if not isinstance(group_counts, dict) or not group_counts:
                raise ValueError(
                    "internacoes_icsap_por_grupo deve ser um objeto JSON "
                    "não vazio em cada indicador."
                )
            if any(
                not isinstance(count, int) or count < 0
                for count in group_counts.values()
            ):
                raise ValueError(
                    "internacoes_icsap_por_grupo deve conter apenas "
                    "contagens inteiras não negativas."
                )
            row["internacoes_icsap_por_grupo"] = json.dumps(group_counts)
        if len(municipalities) != 645 or len(
            {row["codigo_ibge"] for row in municipalities}
        ) != 645:
            raise ValueError(
                "municipios.parquet deve conter os 645 municípios únicos de SP."
            )
        if len(indicators) != 645 or len(
            {(row["codigo_ibge"], row["ano"]) for row in indicators}
        ) != 645:
            raise ValueError(
                "indicadores.parquet deve conter um indicador por município de SP."
            )

    documents: list[dict[str, Any]] = []
    chunks: list[dict[str, Any]] = []
    if all(document_files_present):
        documents = _read_parquet(
            DOCUMENTS_PARQUET,
            {"id", "titulo", "orgao_emissor", "ano_publicacao", "url_fonte"},
        )
        chunks = _read_parquet(
            CHUNKS_PARQUET,
            {
                "id",
                "documento_id",
                "conteudo",
                "capitulo_secao",
                "pagina_inicial",
                "pagina_final",
                "embedding",
            },
        )
        if not documents:
            raise ValueError(f"Nenhum documento encontrado em {DOCUMENTS_PARQUET}.")
        if not chunks:
            raise ValueError(f"Nenhum chunk encontrado em {CHUNKS_PARQUET}.")
        for row_number, chunk in enumerate(chunks, start=1):
            chunk["embedding"] = _vector_literal(chunk["embedding"], row_number)

    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        with engine.begin() as connection:
            if municipalities:
                _load_municipalities(connection, municipalities)
                _load_indicators(connection, indicators)
            if documents:
                _load_documents(connection, documents)
                _load_chunks(connection, chunks)
    finally:
        engine.dispose()

    print(
        f"Carregados {len(municipalities)} municípios, "
        f"{len(indicators)} indicadores, {len(documents)} documentos e "
        f"{len(chunks)} chunks."
    )


if __name__ == "__main__":
    main()
