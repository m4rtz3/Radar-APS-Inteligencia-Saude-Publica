# Banco de dados — Radar APS

O sistema usa PostgreSQL 16 com a extensão `pgvector`. O Docker Compose cria o container `db`, publica a porta `5432` por padrão e persiste os dados no volume `postgres_data`.

## Estrutura

O esquema inicial está em `init.sql` e é aplicado automaticamente pelo Compose **somente quando o volume do PostgreSQL é criado pela primeira vez**.

| Tabela | Conteúdo |
|---|---|
| `municipios` | Código IBGE, nome, região de saúde, população estimada e geometria municipal GeoJSON. |
| `indicadores_aps` | Indicadores por município e ano: UBS, ICSAP total e por grupo, taxa e índice exploratório. |
| `documentos_clinicos` | Metadados dos PDFs de protocolos. |
| `protocolo_chunks` | Texto extraído, seção, intervalo de páginas, embedding vetorial e coluna de busca textual em português. |

Os índices HNSW e GIN em `protocolo_chunks` apoiam, respectivamente, a busca vetorial e a busca textual. A busca híbrida é usada pela API do assistente.

## Inicializar e verificar

Na raiz do projeto:

```powershell
docker compose up -d db
docker compose ps
```

Para consultar a saída de inicialização:

```powershell
docker compose logs db
```

A criação do esquema não carrega dados: use os comandos do [guia do pipeline](../data-pipeline/README.md) para gerar Parquets e popular as tabelas.

## Migrações

Migrações incrementais ficam em `database/migrations/`. Se o volume foi criado antes da adição das contagens de ICSAP por grupo, aplique uma vez a migração `001_icsap_group_counts.sql` antes de carregar indicadores:

```powershell
Get-Content -Raw database\migrations\001_icsap_group_counts.sql | docker compose exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Essa migração adiciona a coluna JSONB e inicializa valores existentes a partir das contagens de hipertensão e diabetes. Não é necessário repeti-la depois de aplicada.

## Conexões e persistência

As variáveis são definidas no `.env`:

- `POSTGRES_DB`, `POSTGRES_USER` e `POSTGRES_PASSWORD`: credenciais e nome do banco.
- `DB_PORT`: porta publicada no host (padrão `5432`).
- `DATABASE_URL`: conexão usada por scripts Python executados no host.

No Compose, o backend usa o hostname interno `db` e o driver `asyncpg`. Os scripts do pipeline usam `DATABASE_URL` com `localhost` e o driver síncrono. Alterações nas variáveis de inicialização do PostgreSQL não modificam um banco/volume já criado.

`docker compose down` mantém o volume. `docker compose down -v` remove o volume `postgres_data` e apaga permanentemente todos os dados do banco; faça backup antes e use apenas quando a intenção for reinicializar do zero.
