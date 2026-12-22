CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE municipios (
    codigo_ibge VARCHAR(6) PRIMARY KEY,
    nome VARCHAR,
    regiao_saude VARCHAR,
    populacao_estimada INTEGER,
    geojson JSONB
);

CREATE TABLE indicadores_aps (
    id SERIAL PRIMARY KEY,
    codigo_ibge VARCHAR(6) REFERENCES municipios(codigo_ibge),
    ano INTEGER,
    qtd_ubs INTEGER,
    cobertura_esf_pct FLOAT,
    total_internacoes_icsap INTEGER,
    internacoes_hipertensao INTEGER,
    internacoes_diabetes INTEGER,
    internacoes_icsap_por_grupo JSONB NOT NULL DEFAULT '{}'::JSONB,
    taxa_icsap_100k FLOAT,
    indice_vulnerabilidade FLOAT
);

CREATE TABLE documentos_clinicos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    titulo VARCHAR,
    orgao_emissor VARCHAR,
    ano_publicacao INTEGER,
    url_fonte VARCHAR
);

CREATE TABLE protocolo_chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    documento_id UUID REFERENCES documentos_clinicos(id),
    conteudo TEXT,
    capitulo_secao VARCHAR,
    pagina_inicial INTEGER,
    pagina_final INTEGER,
    embedding VECTOR(768),
    search_vector TSVECTOR GENERATED ALWAYS AS (
        to_tsvector('portuguese', coalesce(capitulo_secao, '') || ' ' || conteudo)
    ) STORED
);

CREATE INDEX protocolo_chunks_embedding_hnsw_idx
    ON protocolo_chunks USING hnsw (embedding vector_cosine_ops);

CREATE INDEX protocolo_chunks_search_vector_gin_idx
    ON protocolo_chunks USING gin (search_vector);
