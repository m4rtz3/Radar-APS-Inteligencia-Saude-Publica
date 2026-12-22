# Backend — Radar APS

O backend é uma API FastAPI que atende o frontend, consulta os indicadores no PostgreSQL e responde perguntas sobre os documentos clínicos carregados. A API não calcula os indicadores municipais: esse processamento pertence ao [pipeline](../data-pipeline/README.md).

## O que cada parte faz

- `app/main.py`: cria a aplicação, registra as rotas e expõe `/health`.
- `app/api/routes/analytics.py`: entrega o GeoJSON do mapa e os dados de um município.
- `app/api/routes/chat.py`: recebe perguntas e conecta busca e geração da resposta.
- `app/services/embeddings.py`: gera embeddings de consulta com o modelo Gemini `gemini-embedding-001`.
- `app/services/hybrid_search.py`: combina busca vetorial (pgvector) e textual (full-text search em português) e ordena os trechos encontrados.
- `app/services/rag_agent.py`: pede ao Gemini uma resposta estruturada, verifica se as citações correspondem aos trechos recuperados e recusa responder sem evidência.
- `app/schemas/`: define e valida os formatos de entrada e saída da API.
- `app/db/session.py`: configura sessões assíncronas do PostgreSQL usando SQLAlchemy e `asyncpg`.
- `tests/`: testes da busca, embeddings, resposta RAG e rota de chat.
- `eval/`: conjunto de avaliação e relatório gerado pelo script `run_ragas.py`.

O assistente usa protocolos nacionais disponíveis no banco, não protocolos específicos dos municípios. O contexto municipal pode orientar relevância, mas não é evidência clínica. Toda resposta é informativa e não substitui um profissional de saúde.

## Rotas principais

O frontend usa as rotas versionadas:

| Método e rota | Função |
|---|---|
| `GET /health` | Verifica se a API está respondendo. |
| `GET /api/v1/analytics/mapa` | Retorna `FeatureCollection` GeoJSON com municípios e o indicador mais recente disponível. |
| `GET /api/v1/analytics/municipio/{codigo_ibge}` | Retorna os dados de um município por código IBGE de seis dígitos. |
| `POST /api/v1/chat/protocolos` | Pesquisa protocolos e devolve resposta, confiança, evidência e citações. |

O corpo do chat aceita `query` (obrigatório), `context` e `search_terms` (opcionais) e `top_k` (entre 1 e 20; padrão 5). A documentação interativa está em <http://localhost:8001/docs> quando o backend está ativo.

## Executar com Docker Compose

Na raiz do projeto:

```powershell
docker compose up --build -d db backend
docker compose logs -f backend
```

Em outro terminal, confira a API:

```powershell
Invoke-RestMethod http://localhost:8001/health
```

O resultado esperado é `status: ok`. Para subir também o frontend, use `docker compose up --build -d` conforme o [README principal](../README.md). A API depende do banco ativo e dos dados carregados para entregar municípios e protocolos.

## Executar localmente sem container

Crie o ambiente e instale as dependências conforme o [guia do pipeline](../data-pipeline/README.md), que configura um ambiente Python compartilhado. Inicie apenas o banco na raiz:

```powershell
docker compose up -d db
```

Ainda na raiz, rode a API usando o `.env` do projeto:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8001
```

## Testes e avaliação

Os testes usam `pytest`, que não está listado como dependência de produção. Instale-o no ambiente virtual e execute-os a partir da raiz:

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest backend\tests
```

Para avaliar o chat com as perguntas de `eval/test_dataset.json`, mantenha backend, banco e protocolos disponíveis, configure `GEMINI_API_KEY` no `.env` e rode:

```powershell
.\.venv\Scripts\python.exe backend\eval\run_ragas.py
```

O script consulta o endpoint local e usa Gemini como avaliador de fidelidade e relevância. Salva o resultado em `backend/eval/eval_report.md`; depende da disponibilidade do modelo e da cota da API.
