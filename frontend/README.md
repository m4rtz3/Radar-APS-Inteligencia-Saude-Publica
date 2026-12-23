# Frontend — Radar APS

Aplicação web em Next.js que apresenta os indicadores municipais e o assistente de consulta a protocolos clínicos. O frontend não calcula os indicadores nem consulta o PostgreSQL diretamente: busca esses dados na API do backend.

## Páginas e componentes

- `src/app/page.tsx`: painel de indicadores, KPIs e gráfico por categoria de ICSAP. Carrega o GeoJSON por `/api/v1/analytics/mapa`.
- `src/components/municipality-map.tsx`: mapa Leaflet; colore os municípios pelo índice exploratório e permite selecionar uma cidade.
- `src/app/assistente/page.tsx` e `src/components/chat-workspace.tsx`: interface de conversa, envio de pergunta e apresentação de respostas e citações.
- `src/components/navigation.tsx`: navegação entre o painel e o assistente.
- `src/lib/types.ts`: tipos compartilhados do GeoJSON, dos indicadores e da resposta do chat.
- `src/app/globals.css` e `src/app/layout.tsx`: estilos globais e estrutura comum das páginas.

## Requisitos

- Node.js 20 (o Dockerfile usa Node 20).
- Backend e PostgreSQL ativos para obter dados e usar as páginas completas.

## Desenvolvimento local no Windows

Na raiz do projeto, inicie banco e backend:

```powershell
docker compose up -d db backend
```

Em outro PowerShell:

```powershell
Set-Location frontend
npm ci
$env:BACKEND_API_URL = "http://localhost:8001"
npm run dev
```

Abra <http://localhost:3000>. O Next.js encaminha as rotas `/api/v1/*` para `BACKEND_API_URL`; se a variável não estiver definida, usa `http://localhost:8001`.

## Comandos npm

Execute em `frontend\`:

| Comando | Para que serve |
|---|---|
| `npm run dev` | Inicia o servidor de desenvolvimento com atualização automática. |
| `npm run build` | Gera a versão de produção do Next.js. |
| `npm run start` | Serve a versão já compilada; execute `npm run build` antes. |
| `npm run lint` | Verifica o código com ESLint. |

## Usar pelo Docker Compose

Para executar o sistema completo a partir da raiz, use `docker compose up --build -d`. O Compose configura `BACKEND_API_URL=http://backend:8000` para comunicação interna entre os containers. Consulte o [README principal](../README.md) para inicialização, carga de dados e solução de problemas.
