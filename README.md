# Radar APS

O Radar APS reúne indicadores de Atenção Primária à Saúde (APS) dos 645 municípios de São Paulo e um assistente que consulta protocolos clínicos do Ministério da Saúde. O painel ajuda a explorar diferenças entre municípios; o assistente responde com base nos documentos carregados e apresenta citações.

> O índice municipal é exploratório: combina a taxa de internações por condições sensíveis à APS (ICSAP) e a oferta de UBS em uma escala relativa entre municípios. Não é porcentagem, probabilidade nem prova de causalidade ou qualidade da APS. O assistente é informativo e não substitui avaliação profissional.

## Como o projeto funciona

1. O **pipeline** busca e prepara os dados do DATASUS, IBGE e geobr, e transforma PDFs de protocolos em trechos com embeddings.
2. O **PostgreSQL + pgvector** armazena municípios, indicadores, documentos e trechos vetorizados.
3. A **API FastAPI** entrega o GeoJSON e combina busca textual e vetorial para localizar trechos relevantes; o Gemini formula a resposta com citações.
4. O **frontend Next.js** mostra o mapa e os indicadores e envia as perguntas do assistente à API.

## Requisitos

- Windows 10/11 com Docker Desktop aberto e `docker compose`.
- Python 3.12 para rodar o pipeline no Windows.
- Uma chave Gemini (`GEMINI_API_KEY`) para processar protocolos e usar o assistente.
- Internet para baixar as fontes de dados e acessar a API Gemini.

Node.js não é necessário para o uso via Docker Compose.

## Início rápido

Na raiz, crie a configuração local e preencha a chave Gemini em `.env`:

```powershell
Copy-Item .env.example .env
notepad .env
```

Suba os serviços:

```powershell
docker compose up --build -d
docker compose ps
Invoke-RestMethod http://localhost:8001/health
```

Abra <http://localhost:3000>. A primeira subida cria o banco e suas tabelas, mas **não carrega os dados**. Para popular mapa e assistente, siga o [guia do pipeline](data-pipeline/README.md).

Depois da configuração inicial, inicie os serviços com `docker compose up -d`; pare-os com `docker compose down`. Esse comando mantém os dados do banco. `docker compose down -v` apaga o volume e os dados do PostgreSQL — use somente se quiser realmente recriar o banco do zero.

## Guias por pasta

- [Backend — API, busca de protocolos e testes](backend/README.md)
- [Frontend — páginas, desenvolvimento e comandos npm](frontend/README.md)
- [Pipeline de dados — fontes, etapas, comandos e arquivos gerados](data-pipeline/README.md)
- [Banco de dados — tabelas, índices e migrações](database/README.md)

## Serviços locais

| Serviço | Endereço |
|---|---|
| Aplicação web | <http://localhost:3000> |
| Documentação interativa da API | <http://localhost:8001/docs> |
| Saúde da API | <http://localhost:8001/health> |
| PostgreSQL | `localhost:5432` (conexão de banco, não página web) |

As portas podem ser alteradas em `.env` com `FRONTEND_PORT`, `BACKEND_PORT` e `DB_PORT`. A raiz da API em `http://localhost:8001/` pode responder `404`; use `/docs` ou `/health`.

## Problemas comuns

- **O mapa está vazio:** o banco pode estar sem dados. Rode o pipeline descrito no [guia de dados](data-pipeline/README.md).
- **Assistente sem resultados:** confira se os protocolos foram baixados, processados e carregados; confirme também `GEMINI_API_KEY`.
- **API indisponível:** verifique `docker compose ps` e `Invoke-RestMethod http://localhost:8001/health`.
- **Erro de conexão do pipeline:** confirme que o serviço `db` está ativo e que `DATABASE_URL` em `.env` corresponde às credenciais do Compose.
- **Mudou usuário, senha ou banco depois de criar o volume:** o PostgreSQL só aplica essas variáveis ao inicializar um volume novo. Não remova o volume se quiser preservar os dados.
