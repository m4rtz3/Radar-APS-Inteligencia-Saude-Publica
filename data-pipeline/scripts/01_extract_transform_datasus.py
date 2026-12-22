"""Extract and transform municipal APS indicators for São Paulo state."""

from __future__ import annotations

import json
import re
import warnings
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import duckdb
import geobr
import pandas as pd
import pysus


STATE = "SP"
YEAR = 2024
GEOMETRY_YEAR = 2022
MONTHS = tuple(range(1, 13))
SIMPLIFICATION_TOLERANCE = 0.001

# Prefixes and exact subcategories from Annex I of Portaria MS 221/2008.
# Three-character entries are CID-10 prefixes; dotted four-character entries
# are matched exactly after punctuation is removed.
CIDS_ICSAP: dict[str, tuple[str, ...]] = {
    "prevencao_imunizacao": (
        "A37", "A36", "A33", "A34", "A35", "B26", "B06", "B05", "A95",
        "B16", "G00.0", "A17.0", "A19", "A15", "A16", "A17", "A18",
        "I00", "I01", "I02", "A51", "A52", "A53", "B50", "B51", "B52",
        "B53", "B54", "B77",
    ),
    "gastroenterites": ("E86", *(f"A{code:02d}" for code in range(10))),
    "anemia": ("D50",),
    "deficiencias_nutricionais": (
        *(f"E{code}" for code in range(40, 47)),
        *(f"E{code}" for code in range(50, 65)),
    ),
    "infeccoes_ouvido_nariz_garganta": (
        "H66", "J00", "J01", "J02", "J03", "J06", "J31",
    ),
    "pneumonias_bacterianas": (
        "J13", "J14", "J15.3", "J15.4", "J15.8", "J15.9", "J18.1",
    ),
    "asma": ("J45", "J46"),
    "doencas_pulmonares": (
        "J20", "J21", "J40", "J41", "J42", "J43", "J47", "J44",
    ),
    "hipertensao": ("I10", "I11"),
    "angina": ("I20",),
    "insuficiencia_cardiaca": ("I50", "J81"),
    "doencas_cerebrovasculares": (
        *(f"I{code}" for code in range(63, 68)),
        "I69", "G45", "G46",
    ),
    "diabetes": tuple(f"E{code}" for code in range(10, 15)),
    "epilepsias": ("G40", "G41"),
    "infeccao_rim_trato_urinario": (
        "N10", "N11", "N12", "N30", "N34", "N39.0",
    ),
    "infeccao_pele_tecido_subcutaneo": (
        "A46", "L01", "L02", "L03", "L04", "L08",
    ),
    "doenca_inflamatoria_pelvica": (
        "N70", "N71", "N72", "N73", "N75", "N76",
    ),
    "ulcera_gastrointestinal": (
        *(f"K{code}" for code in range(25, 29)),
        "K92.0", "K92.1", "K92.2",
    ),
    "pre_natal_parto": ("O23", "A50", "P35.0"),
}

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PIPELINE_DIR = PROJECT_ROOT / "data-pipeline"
PROCESSED_DIR = PIPELINE_DIR / "processed"
IBGE_POPULATION_URL = (
    "https://servicodados.ibge.gov.br/api/v3/agregados/6579/"
    f"periodos/{YEAR}/variaveis/9324"
)


def _column_name(columns: list[str], candidates: tuple[str, ...], source: str) -> str:
    lookup = {column.upper(): column for column in columns}
    for candidate in candidates:
        if candidate.upper() in lookup:
            return lookup[candidate.upper()]
    raise ValueError(
        f"Não encontrei uma coluna de {source}. "
        f"Esperava uma destas: {', '.join(candidates)}. "
        f"Colunas disponíveis: {', '.join(columns)}"
    )


def _sql_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def _sql_string(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _municipality_code(value: object) -> str:
    digits = re.sub(r"\D", "", str(value))
    if len(digits) < 6:
        raise ValueError(f"Código IBGE municipal inválido: {value!r}")
    return digits[:6]


def _fetch_population_estimates() -> dict[str, int]:
    params = urlencode({"localidades": "N6[N3[35]]"})
    request = Request(
        f"{IBGE_POPULATION_URL}?{params}",
        headers={"User-Agent": "radar-aps-data-pipeline/1.0"},
    )
    with urlopen(request, timeout=60) as response:
        payload = json.load(response)

    try:
        series = payload[0]["resultados"][0]["series"]
        population = {
            _municipality_code(item["localidade"]["id"]):
                int(item["serie"][str(YEAR)])
            for item in series
            if item["serie"].get(str(YEAR)) not in (None, "", "-")
        }
    except (IndexError, KeyError, TypeError, ValueError) as exc:
        raise ValueError(
            "A resposta da API de estimativas populacionais do IBGE "
            "não correspondeu ao formato esperado."
        ) from exc

    if len(population) != 645:
        raise ValueError(
            f"A API do IBGE retornou {len(population)} estimativas para SP; "
            "eram esperados 645 municípios."
        )
    return population


def _municipalities() -> pd.DataFrame:
    # In the Python API, the state abbreviation is passed as code_muni.
    boundaries = geobr.read_municipality(
        year=GEOMETRY_YEAR,
        code_muni=STATE,
        simplified=True,
    )
    if len(boundaries) != 645:
        raise ValueError(
            f"geobr retornou {len(boundaries)} municípios para SP; "
            "eram esperados 645."
        )

    code_column = _column_name(
        list(boundaries.columns),
        ("code_muni", "codigo_ibge", "cd_mun"),
        "código IBGE do geobr",
    )
    name_column = _column_name(
        list(boundaries.columns),
        ("name_muni", "nome_municipio", "name_municipality"),
        "nome do município do geobr",
    )
    if boundaries.crs is None:
        raise ValueError("O geodataframe do geobr não informa seu CRS.")

    boundaries = boundaries.to_crs("EPSG:4326")
    population = _fetch_population_estimates()
    rows = []
    for _, row in boundaries.iterrows():
        code = _municipality_code(row[code_column])
        geometry = row.geometry
        if geometry is None or geometry.is_empty:
            raise ValueError(f"Geometria ausente para o município {code}.")
        simplified = geometry.simplify(
            SIMPLIFICATION_TOLERANCE,
            preserve_topology=True,
        )
        if code not in population:
            raise ValueError(f"População estimada não encontrada para {code}.")
        rows.append(
            {
                "codigo_ibge": code,
                "nome": row[name_column],
                "populacao_estimada": population[code],
                "geojson": json.dumps(
                    simplified.__geo_interface__,
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            }
        )

    municipalities = pd.DataFrame(rows)
    if municipalities["codigo_ibge"].nunique() != 645:
        raise ValueError("Há códigos IBGE duplicados entre os municípios de SP.")
    return municipalities


def _download_files(dataset: str, group: str) -> list[str]:
    fetcher = getattr(pysus.ftp, dataset)
    result = fetcher(
        state=STATE,
        year=YEAR,
        month=list(MONTHS),
        group=group,
        download=True,
        as_dataframe=False,
        show_progress=True,
    )
    files = list(result)
    paths = [
        str(getattr(item, "path", item))
        for item in files
    ]
    if not paths:
        raise RuntimeError(
            f"PySUS não encontrou arquivos {dataset.upper()}-{group} "
            f"para {STATE}/{YEAR}."
        )
    return paths


def _register_parquets(
    connection: duckdb.DuckDBPyConnection,
    table: str,
    paths: list[str],
) -> list[str]:
    relation = connection.from_parquet(paths, union_by_name=True)
    connection.register(table, relation)
    return list(relation.columns)


def _active_filter(columns: list[str]) -> str:
    for candidate in ("CO_MOTIVO_DESAB", "MOTIVO_DESATIVACAO"):
        match = next((name for name in columns if name.upper() == candidate), None)
        if match:
            column = _sql_identifier(match)
            return (
                f"coalesce(trim(cast({column} AS VARCHAR)), '') "
                "IN ('', '0', '00', '000')"
            )

    for candidate in ("ST_ATIVO", "TP_SITUACAO", "IND_SITUACAO", "SITUACAO"):
        match = next((name for name in columns if name.upper() == candidate), None)
        if match:
            column = _sql_identifier(match)
            return (
                f"upper(trim(cast({column} AS VARCHAR))) "
                "IN ('1', 'A', 'ATIVO', 'ACTIVE', 'S', 'SIM')"
            )

    for candidate in ("DT_DESATIVACAO", "DATA_DESATIVACAO"):
        match = next((name for name in columns if name.upper() == candidate), None)
        if match:
            return f"{_sql_identifier(match)} IS NULL"

    if all(
        any(column.upper() == candidate for column in columns)
        for candidate in ("CNES", "TP_UNID", "COMPETEN")
    ):
        warnings.warn(
            "O layout mensal CNES-ST não contém coluna de situação; "
            "serão considerados os estabelecimentos da competência mais recente.",
            RuntimeWarning,
            stacklevel=2,
        )
        return "TRUE"

    raise ValueError(
        "Não encontrei no CNES-ST uma coluna que permita identificar "
        "estabelecimentos ativos nem um layout de competência CNES-ST."
    )


def _cid_prefix_rows() -> pd.DataFrame:
    rows = []
    for group, codes in CIDS_ICSAP.items():
        for code in codes:
            normalized = re.sub(r"[^A-Z0-9]", "", code.upper())
            rows.append(
                {
                    "grupo": group,
                    "prefixo": normalized,
                    "somente_prefixo": len(normalized) == 3,
                }
            )
    return pd.DataFrame(rows)


def _register_icsap_group_views(connection: duckdb.DuckDBPyConnection) -> None:
    connection.execute(
        """
        CREATE TEMP VIEW icsap_group_counts AS
        SELECT
            d.codigo_ibge,
            p.grupo,
            count(DISTINCT d.source_row)::BIGINT AS internacoes
        FROM sih_deduplicated d
        JOIN municipalities_input m USING (codigo_ibge)
        JOIN icsap_prefixes p
          ON (
              (p.somente_prefixo AND starts_with(d.cid, p.prefixo))
              OR (NOT p.somente_prefixo AND d.cid = p.prefixo)
          )
        GROUP BY d.codigo_ibge, p.grupo
        """
    )
    connection.execute(
        """
        CREATE TEMP VIEW icsap_group_totals AS
        SELECT
            m.codigo_ibge,
            to_json(
                map(
                    list(groups.grupo),
                    list(coalesce(counts.internacoes, 0))
                )
            ) AS internacoes_icsap_por_grupo
        FROM municipalities_input m
        CROSS JOIN (SELECT DISTINCT grupo FROM icsap_prefixes) groups
        LEFT JOIN icsap_group_counts counts
          ON counts.codigo_ibge = m.codigo_ibge
         AND counts.grupo = groups.grupo
        GROUP BY m.codigo_ibge
        """
    )


def _write_parquet(
    connection: duckdb.DuckDBPyConnection,
    table: str,
    output_path: Path,
) -> None:
    path = _sql_string(output_path.resolve().as_posix())
    connection.execute(
        f"COPY {table} TO {path} (FORMAT PARQUET, COMPRESSION ZSTD)"
    )


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    municipalities = _municipalities()

    sih_files = _download_files("sih", "RD")
    cnes_files = _download_files("cnes", "ST")

    with duckdb.connect() as connection:
        connection.register("municipalities_input", municipalities)
        _write_parquet(
            connection,
            "municipalities_input",
            PROCESSED_DIR / "municipios.parquet",
        )
        connection.register("icsap_prefixes", _cid_prefix_rows())
        sih_columns = _register_parquets(connection, "sih_raw", sih_files)
        cnes_columns = _register_parquets(connection, "cnes_raw", cnes_files)

        sih_municipality = _sql_identifier(
            _column_name(
                sih_columns,
                ("MUNIC_RES", "CODMUNRES", "MUNICIPIO_RESIDENCIA"),
                "município de residência do SIH-RD",
            )
        )
        sih_diagnosis = _sql_identifier(
            _column_name(
                sih_columns,
                ("DIAG_PRINC",),
                "diagnóstico principal do SIH-RD",
            )
        )
        sih_aih_column = next(
            (column for column in sih_columns if column.upper() == "N_AIH"),
            None,
        )
        aih_expression = (
            f"nullif(trim(cast({_sql_identifier(sih_aih_column)} "
            "AS VARCHAR)), '')"
            if sih_aih_column
            else "NULL::VARCHAR"
        )

        cnes_municipality = _sql_identifier(
            _column_name(
                cnes_columns,
                ("CODUFMUN", "CO_MUNICIPIO_GESTOR", "MUNICIPIO"),
                "município do CNES-ST",
            )
        )
        cnes_facility = _sql_identifier(
            _column_name(
                cnes_columns,
                ("CNES", "CO_CNES", "CO_UNIDADE"),
                "identificador do estabelecimento do CNES-ST",
            )
        )
        cnes_type = _sql_identifier(
            _column_name(
                cnes_columns,
                ("TP_UNIDADE", "CO_TIPO_UNIDADE", "TP_UNID"),
                "tipo do estabelecimento do CNES-ST",
            )
        )
        cnes_competence = _sql_identifier(
            _column_name(cnes_columns, ("COMPETEN",), "competência do CNES-ST")
        )
        active_filter = _active_filter(cnes_columns)

        connection.execute(
            f"""
            CREATE TEMP VIEW sih_normalized AS
            SELECT
                CASE
                    WHEN length(municipality_code) >= 7
                        THEN substr(municipality_code, 1, 6)
                    WHEN length(municipality_code) = 6
                        THEN municipality_code
                    ELSE NULL
                END AS codigo_ibge,
                regexp_replace(
                    upper(cast({sih_diagnosis} AS VARCHAR)),
                    '[^A-Z0-9]', '', 'g'
                ) AS cid,
                {aih_expression} AS numero_aih,
                row_number() OVER () AS source_row
            FROM (
                SELECT
                    regexp_replace(
                        cast({sih_municipality} AS VARCHAR),
                        '[^0-9]', '', 'g'
                    ) AS municipality_code,
                    {sih_diagnosis}
                    {f', {_sql_identifier(sih_aih_column)}' if sih_aih_column else ''}
                FROM sih_raw
            ) AS sih_source
            """
        )
        connection.execute(
            """
            CREATE TEMP VIEW sih_deduplicated AS
            SELECT *
            FROM sih_normalized
            QUALIFY numero_aih IS NULL
                OR row_number() OVER (
                    PARTITION BY numero_aih ORDER BY source_row
                ) = 1
            """
        )

        connection.execute(
            f"""
            CREATE TEMP VIEW cnes_latest AS
            SELECT *
            FROM cnes_raw
            WHERE nullif(trim(cast({cnes_competence} AS VARCHAR)), '') IS NOT NULL
            QUALIFY cast({cnes_competence} AS VARCHAR) = max(
                cast({cnes_competence} AS VARCHAR)
            ) OVER ()
            """
        )
        connection.execute(
            f"""
            CREATE TEMP VIEW ubs_by_municipality AS
            SELECT
                CASE
                    WHEN length(municipality_code) >= 7
                        THEN substr(municipality_code, 1, 6)
                    WHEN length(municipality_code) = 6
                        THEN municipality_code
                    ELSE NULL
                END AS codigo_ibge,
                count(DISTINCT cast({cnes_facility} AS VARCHAR))::BIGINT
                    AS qtd_ubs
            FROM (
                SELECT
                    regexp_replace(
                        cast({cnes_municipality} AS VARCHAR),
                        '[^0-9]', '', 'g'
                    ) AS municipality_code,
                    {cnes_facility}
                FROM cnes_latest
                WHERE {active_filter}
                  AND lpad(
                      trim(cast({cnes_type} AS VARCHAR)),
                      2,
                      '0'
                  ) IN ('01', '02')
            )
            GROUP BY codigo_ibge
            """
        )
        _register_icsap_group_views(connection)

        connection.execute(
            f"""
            CREATE TEMP VIEW indicadores_tratados AS
            WITH internacoes AS (
                SELECT
                    d.codigo_ibge,
                    count(*) FILTER (
                        WHERE EXISTS (
                            SELECT 1
                            FROM icsap_prefixes p
                            WHERE (
                                  (p.somente_prefixo
                                   AND starts_with(d.cid, p.prefixo))
                                  OR (NOT p.somente_prefixo
                                      AND d.cid = p.prefixo)
                              )
                        )
                    )::BIGINT AS total_internacoes_icsap
                FROM sih_deduplicated d
                JOIN municipalities_input m USING (codigo_ibge)
                GROUP BY d.codigo_ibge
            ),
            grupos AS (
                SELECT
                    codigo_ibge,
                    coalesce(
                        max(internacoes) FILTER (WHERE grupo = 'hipertensao'),
                        0
                    )::BIGINT AS internacoes_hipertensao,
                    coalesce(
                        max(internacoes) FILTER (WHERE grupo = 'diabetes'),
                        0
                    )::BIGINT AS internacoes_diabetes
                FROM icsap_group_counts
                GROUP BY codigo_ibge
            ),
            base AS (
                SELECT
                    m.codigo_ibge,
                    {YEAR}::INTEGER AS ano,
                    coalesce(u.qtd_ubs, 0)::INTEGER AS qtd_ubs,
                    coalesce(i.total_internacoes_icsap, 0)::INTEGER
                        AS total_internacoes_icsap,
                    coalesce(g.internacoes_hipertensao, 0)::INTEGER
                        AS internacoes_hipertensao,
                    coalesce(g.internacoes_diabetes, 0)::INTEGER
                        AS internacoes_diabetes,
                    gt.internacoes_icsap_por_grupo,
                    m.populacao_estimada,
                    CASE
                        WHEN m.populacao_estimada > 0
                        THEN coalesce(i.total_internacoes_icsap, 0)
                             * 100000.0 / m.populacao_estimada
                        ELSE NULL
                    END AS taxa_icsap_100k,
                    CASE
                        WHEN m.populacao_estimada > 0
                        THEN coalesce(u.qtd_ubs, 0) * 10000.0
                             / m.populacao_estimada
                        ELSE NULL
                    END AS ubs_por_10k
                FROM municipalities_input m
                LEFT JOIN internacoes i USING (codigo_ibge)
                LEFT JOIN grupos g USING (codigo_ibge)
                LEFT JOIN icsap_group_totals gt USING (codigo_ibge)
                LEFT JOIN ubs_by_municipality u USING (codigo_ibge)
            ),
            normalized AS (
                SELECT
                    *,
                    CASE
                        WHEN max(taxa_icsap_100k) OVER ()
                             = min(taxa_icsap_100k) OVER ()
                            THEN 0.5
                        ELSE (taxa_icsap_100k - min(taxa_icsap_100k) OVER ())
                             / nullif(
                                 max(taxa_icsap_100k) OVER ()
                                 - min(taxa_icsap_100k) OVER (),
                                 0
                             )
                    END AS taxa_normalizada,
                    CASE
                        WHEN max(ubs_por_10k) OVER ()
                             = min(ubs_por_10k) OVER ()
                            THEN 0.5
                        ELSE (ubs_por_10k - min(ubs_por_10k) OVER ())
                             / nullif(
                                 max(ubs_por_10k) OVER ()
                                 - min(ubs_por_10k) OVER (),
                                 0
                             )
                    END AS oferta_normalizada
                FROM base
            )
            SELECT
                codigo_ibge,
                ano,
                qtd_ubs,
                total_internacoes_icsap,
                internacoes_hipertensao,
                internacoes_diabetes,
                internacoes_icsap_por_grupo,
                taxa_icsap_100k,
                least(
                    1.0,
                    greatest(
                        0.0,
                        (coalesce(taxa_normalizada, 0.5)
                         + 1.0 - coalesce(oferta_normalizada, 0.5)) / 2.0
                    )
                ) AS indice_vulnerabilidade
            FROM normalized
            """
        )
        _write_parquet(
            connection,
            "indicadores_tratados",
            PROCESSED_DIR / "indicadores.parquet",
        )


if __name__ == "__main__":
    main()
