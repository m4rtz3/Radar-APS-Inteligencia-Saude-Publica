# Relatório de avaliação do chat de protocolos

- Executado em: 2026-12-22T18:47:39.093327+00:00
- Endpoint: `http://localhost:8001/api/v1/chat/protocolos`
- Casos: 10
- Correspondência de `encontrou_embasamento`: sem respostas avaliáveis
- Faithfulness média (juiz Gemini): não disponível
- Relevância média (juiz Gemini): não disponível

O juiz avalia as respostas usando os chunks recuperados diretamente do banco local. Resultados dependem dos protocolos carregados, do endpoint disponível e do modelo Gemini.

| Caso | Tema | Esperado | Encontrado | Faithfulness | Relevância | Resultado / erro |
|---|---|---:|---:|---:|---:|---|
| hipertensao-diagnostico | hipertensao | True | — | — | — | ERRO: HTTP 500: Internal Server Error |
| hipertensao-medida-fora-consultorio | hipertensao | True | — | — | — | ERRO: HTTP 500: Internal Server Error |
| hipertensao-estilo-vida | hipertensao | True | — | — | — | ERRO: HTTP 500: Internal Server Error |
| hipertensao-acompanhamento | hipertensao | True | — | — | — | ERRO: HTTP 500: Internal Server Error |
| diabetes-diagnostico | diabetes | True | — | — | — | ERRO: HTTP 500: Internal Server Error |
| diabetes-meta-glicemica | diabetes | True | — | — | — | ERRO: HTTP 500: Internal Server Error |
| diabetes-autocuidado | diabetes | True | — | — | — | ERRO: HTTP 500: Internal Server Error |
| diabetes-rastreamento-complicacoes | diabetes | True | — | — | — | ERRO: HTTP 500: Internal Server Error |
| fora-escopo-apendicite | fora_escopo | False | — | — | — | ERRO: HTTP 500: Internal Server Error |
| fora-escopo-trombose | fora_escopo | False | — | — | — | ERRO: HTTP 500: Internal Server Error |
