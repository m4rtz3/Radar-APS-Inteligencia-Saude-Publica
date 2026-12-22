# Pipeline de dados — Radar APS

O pipeline prepara dois conjuntos independentes de dados para o sistema:

- **Mapa e indicadores municipais:** busca dados públicos do DATASUS, IBGE e geobr, calcula contagens e taxas para os 645 municípios de São Paulo e salva arquivos Parquet.
- **Assistente clínico:** baixa protocolos oficiais do Ministério da Saúde, extrai texto dos PDFs, divide em trechos, gera embeddings pela API Gemini e salva outros Parquets.
- **Carga no banco:** grava os arquivos preparados no PostgreSQL, onde a API consulta indicadores, documentos e trechos.

Os scripts são executados no Windows, fora do Docker; o PostgreSQL continua rodando no Compose. Os arquivos brutos e processados ficam em `data-pipeline/raw/` e `data-pipeline/processed/` e não são gerados ao iniciar os containers.

## Requisitos e ambiente

- Windows 10/11, Python 3.12 e Docker Desktop com Compose.
- Conexão com a internet para DATASUS, IBGE, geobr, Ministério da Saúde e Gemini.
- `GEMINI_API_KEY` configurada em `.env` para ingerir protocolos.
- Serviço `db` ativo antes da etapa de carga.

Na raiz do repositório, crie `.env` a partir do exemplo, se ainda não existir. Para criar um ambiente isolado e instalar as dependências do pipeline e da API:

```powershell
py -3.12 --version
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r data-pipeline\requirements.txt -r backend\requirements.txt
```

Configure `GEMINI_API_KEY` em `.env`. O pipeline de indicadores não precisa da chave; a ingestão dos PDFs e o assistente precisam.

## Fluxo completo

Execute os comandos a partir da raiz do projeto e nesta ordem:

### 1. Preparar indicadores do mapa

```powershell
.\.venv\Scripts\python.exe data-pipeline\scripts\01_extract_transform_datasus.py
```

Busca SIH-RD (internações) e CNES-ST (estabelecimentos) de São Paulo em 2024, limites municipais do geobr e estimativas populacionais do IBGE. Deduplica internações quando há identificador de AIH, conta estabelecimentos UBS no período mais recente e classifica ICSAP pelas categorias da Portaria SAS/MS nº 221/2008.

Gera:

- `data-pipeline/processed/municipios.parquet`: código IBGE, nome, população estimada e geometria GeoJSON.
- `data-pipeline/processed/indicadores.parquet`: ano, UBS, internações, contagens por grupo, taxa de ICSAP e índice municipal.

O script valida que os 645 municípios estejam presentes. Se o layout CNES-ST não fornecer uma coluna de situação, ele avisa e considera os registros da competência mais recente, sem inferir situação a partir de `DT_ATUAL`.

### 2. Baixar protocolos oficiais

```powershell
.\.venv\Scripts\python.exe data-pipeline\scripts\download_ms_protocols.py
```

Baixa o conjunto inicial selecionado (asma, diabetes tipos 1 e 2, DPOC, dislipidemia, hanseníase, hipertensão, IST e tabagismo) para `data-pipeline/raw/protocolos/`. Os arquivos são protocolos nacionais, não documentos próprios de cada município. PDFs existentes são mantidos; para substituí-los por cópias atuais, use:

```powershell
.\.venv\Scripts\python.exe data-pipeline\scripts\download_ms_protocols.py --force
```

### 3. Extrair texto e gerar embeddings

```powershell
.\.venv\Scripts\python.exe data-pipeline\scripts\02_ingest_pdfs.py
```

Lê os PDFs de `raw/protocolos`, extrai texto e páginas, separa trechos de até 4.800 caracteres com sobreposição de 300 e gera embeddings Gemini de 768 dimensões. Produz:

- `data-pipeline/processed/documentos_clinicos.parquet`
- `data-pipeline/processed/protocolo_chunks.parquet`

PDFs digitalizados sem camada de texto podem não ser extraídos. A geração usa a API Gemini, respeita intervalos entre lotes e pode levar dezenas de minutos; uma cota diária esgotada exige aguardar ou usar outro projeto Gemini.

### 4. Carregar os arquivos no PostgreSQL

Inicie o banco e aplique a migração descrita no [guia do banco](../database/README.md), caso seja necessária:

```powershell
docker compose up -d db
```

Depois carregue os Parquets:

```powershell
.\.venv\Scripts\python.exe data-pipeline\scripts\03_load_db.py
```

O script usa `DATABASE_URL` do `.env`, valida os arquivos e dimensões dos embeddings e faz upsert de municípios e documentos. Para indicadores do mesmo município/ano, substitui os registros existentes. Pode carregar apenas o grupo municipal ou apenas o grupo de protocolos, desde que os Parquets de cada grupo estejam completos.

Quando o banco informar os registros carregados, recarregue <http://localhost:3000>. O mapa requer os Parquets municipais carregados; o assistente requer documentos e chunks no banco.

## Interpretação do índice

O total de ICSAP já inclui as 19 categorias oficiais; o gráfico apenas detalha esse total. O índice exibido é um escore exploratório de 0 a 100, calculado pela média entre a taxa de ICSAP por 100 mil habitantes e a oferta inversa de UBS por 10 mil, normalizadas entre os municípios paulistas. Portanto, `87 pontos` indica uma posição relativa nesse recorte, não uma porcentagem de vulnerabilidade nem uma probabilidade, e não demonstra causalidade.

O cálculo atual usa população total e contagem de UBS. Uma comparação epidemiológica mais robusta precisaria padronizar taxas por idade/sexo e considerar cobertura de equipes, oferta hospitalar e contexto socioeconômico. Use o escore como sinal para investigação, não como avaliação causal da APS.

Referências metodológicas: [Portaria SAS/MS nº 221/2008](https://bvsms.saude.gov.br/bvs/saudelegis/sas/2008/prt0221_17_04_2008.html); [Alfradique et al. (2009)](https://doi.org/10.1590/S0102-311X2009000600016); [Nedel et al. (2011)](https://doi.org/10.1590/S1413-81232011000700046); [Macinko et al. (2011)](https://doi.org/10.2105/AJPH.2010.198887); [Magalhães & Morais Neto (2017)](https://doi.org/10.1590/1413-81232017226.16632016).

## Testes do pipeline

Os testes também usam `pytest` (instale com `.\.venv\Scripts\python.exe -m pip install pytest`, se necessário). Na raiz:

```powershell
.\.venv\Scripts\python.exe -m pytest data-pipeline\tests
```

Os testes verificam a preparação de colunas, ingestão de texto/embeddings e download de protocolos; não baixam o conjunto completo nem substituem uma carga real.
