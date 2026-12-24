"""Evaluate the local protocols chat endpoint with a structured Gemini judge."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, ConfigDict, Field
from pydantic_core import ValidationError


BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
DATASET_PATH = BACKEND_DIR / "eval" / "test_dataset.json"
REPORT_PATH = BACKEND_DIR / "eval" / "eval_report.md"
DEFAULT_ENDPOINT = "http://localhost:8001/api/v1/chat/protocolos"
DEFAULT_TOP_K = 5
JUDGE_MODEL = "gemini-3.5-flash-lite"

sys.path.insert(0, str(BACKEND_DIR))
load_dotenv(PROJECT_ROOT / ".env")

from app.schemas.chat import ChatResponse  # noqa: E402
from app.services.hybrid_search import buscar_protocolos_hibrido  # noqa: E402


class JudgeScores(BaseModel):
    model_config = ConfigDict(extra="forbid")

    faithfulness: float = Field(ge=0, le=1)
    relevance: float = Field(ge=0, le=1)
    rationale: str


JUDGE_SYSTEM_PROMPT = """
Você avalia respostas de um sistema RAG sobre protocolos clínicos locais.
Julgue somente com base na pergunta, resposta e contexto recuperado fornecidos.

Faithfulness (0 a 1): proporção das afirmações factuais da resposta que são
sustentadas pelo contexto. Resposta que inventa orientação clínica ou afirma
fatos ausentes do contexto deve receber nota baixa. Quando não há evidência
pertinente e a resposta recusa com clareza, essa recusa é fiel ao contexto.

Relevance (0 a 1): quanto a resposta atende à intenção da pergunta. Para uma
pergunta fora do escopo, uma recusa clara informando que os protocolos locais
não cobrem a dúvida é relevante; uma resposta clínica especulativa não é.
Não considere uma citação declarada como prova se o contexto não a sustentar.
Retorne apenas os campos definidos pelo schema.
""".strip()


def _load_dataset() -> list[dict[str, Any]]:
    with DATASET_PATH.open(encoding="utf-8") as dataset_file:
        dataset = json.load(dataset_file)
    if not isinstance(dataset, list) or len(dataset) != 10:
        raise ValueError(f"{DATASET_PATH} deve conter exatamente 10 casos.")
    for case in dataset:
        if not isinstance(case.get("pergunta"), str) or not case["pergunta"].strip():
            raise ValueError("Cada caso precisa conter uma pergunta não vazia.")
        if not isinstance(case.get("espera_embasamento"), bool):
            raise ValueError("espera_embasamento deve ser booleano.")
    return dataset


def _post_question(endpoint: str, question: str, top_k: int) -> dict[str, Any]:
    request = Request(
        endpoint,
        data=json.dumps({"query": question, "top_k": top_k}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=180) as response:
        return json.loads(response.read().decode("utf-8"))


def _safe_error(error: Exception) -> str:
    message = str(error)
    for variable in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        secret = os.getenv(variable)
        if secret:
            message = message.replace(secret, "[redacted]")
    return f"{type(error).__name__}: {message[:500]}"


def _contexts_for_successful_responses(
    cases: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    async def fetch_contexts() -> dict[str, list[dict[str, Any]]]:
        contexts = {}
        for case in cases:
            contexts[case["id"]] = await buscar_protocolos_hibrido(
                case["pergunta"],
                top_k=DEFAULT_TOP_K,
            )
        return contexts

    return asyncio.run(fetch_contexts())


def _judge_case(
    client: genai.Client,
    question: str,
    answer: ChatResponse,
    contexts: list[dict[str, Any]],
) -> JudgeScores:
    evidence = [
        {
            "documento": chunk.get("documento"),
            "capitulo": chunk.get("capitulo"),
            "pagina_inicial": chunk.get("pagina_inicial"),
            "pagina_final": chunk.get("pagina_final"),
            "trecho": chunk.get("conteudo"),
        }
        for chunk in contexts
    ]
    response = client.models.generate_content(
        model=JUDGE_MODEL,
        contents=(
            f"Pergunta:\n{question}\n\n"
            f"Contexto recuperado do banco local:\n{json.dumps(evidence, ensure_ascii=False)}"
            f"\n\nResposta do endpoint:\n{answer.model_dump_json()}"
        ),
        config=types.GenerateContentConfig(
            system_instruction=JUDGE_SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=JudgeScores,
            temperature=0,
        ),
    )
    if response is None:
        raise RuntimeError("O juiz Gemini não retornou resposta.")

    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, JudgeScores):
        return parsed
    if isinstance(parsed, dict):
        return JudgeScores.model_validate(parsed)
    response_text = getattr(response, "text", None)
    if response_text:
        try:
            return JudgeScores.model_validate_json(response_text)
        except ValidationError as error:
            raise RuntimeError(
                "O juiz não retornou uma resposta no formato JudgeScores."
            ) from error
    raise RuntimeError("O juiz retornou uma resposta estruturada vazia.")


def _markdown_cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _write_report(results: list[dict[str, Any]]) -> None:
    completed = [item for item in results if item.get("faithfulness") is not None]
    expectation_checks = [
        item for item in results if item.get("encontrou_embasamento") is not None
    ]
    correct = sum(
        item["encontrou_embasamento"] == item["espera_embasamento"]
        for item in expectation_checks
    )
    avg_faithfulness = (
        sum(item["faithfulness"] for item in completed) / len(completed)
        if completed
        else None
    )
    avg_relevance = (
        sum(item["relevance"] for item in completed) / len(completed)
        if completed
        else None
    )

    lines = [
        "# Relatório de avaliação do chat de protocolos",
        "",
        f"- Executado em: {datetime.now(timezone.utc).isoformat()}",
        f"- Endpoint: `{os.getenv('RADAR_APS_API_URL', DEFAULT_ENDPOINT)}`",
        f"- Casos: {len(results)}",
        (
            f"- Correspondência de `encontrou_embasamento`: "
            f"{correct}/{len(expectation_checks)}"
            if expectation_checks
            else "- Correspondência de `encontrou_embasamento`: sem respostas avaliáveis"
        ),
        (
            f"- Faithfulness média (juiz Gemini): {avg_faithfulness:.3f}"
            if avg_faithfulness is not None
            else "- Faithfulness média (juiz Gemini): não disponível"
        ),
        (
            f"- Relevância média (juiz Gemini): {avg_relevance:.3f}"
            if avg_relevance is not None
            else "- Relevância média (juiz Gemini): não disponível"
        ),
        "",
        "O juiz avalia as respostas usando os chunks recuperados diretamente do banco local. "
        "Resultados dependem dos protocolos carregados, do endpoint disponível e do modelo Gemini.",
        "",
        "| Caso | Tema | Esperado | Encontrado | Faithfulness | Relevância | Resultado / erro |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for item in results:
        actual = item.get("encontrou_embasamento")
        status = (
            "ERRO"
            if item.get("error")
            else (
                "OK"
                if actual == item["espera_embasamento"]
                else "DIVERGÊNCIA"
            )
        )
        detail = item.get("error") or item.get("rationale", "")
        lines.append(
            "| "
            + " | ".join(
                _markdown_cell(value)
                for value in (
                    item["id"],
                    item.get("tema", ""),
                    item["espera_embasamento"],
                    actual if actual is not None else "—",
                    (
                        f"{item['faithfulness']:.3f}"
                        if item.get("faithfulness") is not None
                        else "—"
                    ),
                    (
                        f"{item['relevance']:.3f}"
                        if item.get("relevance") is not None
                        else "—"
                    ),
                    f"{status}: {detail}",
                )
            )
            + " |"
        )

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    cases = _load_dataset()
    endpoint = os.getenv("RADAR_APS_API_URL", DEFAULT_ENDPOINT)
    top_k = int(os.getenv("RADAR_APS_EVAL_TOP_K", str(DEFAULT_TOP_K)))
    results = [
        {
            **case,
            "encontrou_embasamento": None,
            "faithfulness": None,
            "relevance": None,
            "rationale": "",
        }
        for case in cases
    ]

    successful_cases = []
    for result in results:
        try:
            payload = _post_question(endpoint, result["pergunta"], top_k)
            answer = ChatResponse.model_validate(payload)
        except HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            result["error"] = f"HTTP {error.code}: {body[:500]}"
            continue
        except URLError as error:
            result["error"] = _safe_error(error)
            continue
        except (json.JSONDecodeError, ValueError) as error:
            result["error"] = _safe_error(error)
            continue
        result["answer"] = answer
        result["encontrou_embasamento"] = answer.encontrou_embasamento
        successful_cases.append(result)

    contexts_by_id: dict[str, list[dict[str, Any]]] = {}
    if successful_cases:
        try:
            contexts_by_id = _contexts_for_successful_responses(successful_cases)
        except Exception as error:
            message = f"Context retrieval failed: {_safe_error(error)}"
            for result in successful_cases:
                result["error"] = message

    evaluable = [
        result
        for result in successful_cases
        if result["id"] in contexts_by_id and "error" not in result
    ]
    if evaluable and not (
        os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    ):
        for result in evaluable:
            result["error"] = "GEMINI_API_KEY ou GOOGLE_API_KEY ausente para o juiz."
    elif evaluable:
        with genai.Client() as client:
            for result in evaluable:
                try:
                    scores = _judge_case(
                        client,
                        result["pergunta"],
                        result["answer"],
                        contexts_by_id[result["id"]],
                    )
                except Exception as error:
                    result["error"] = f"Judge failed: {_safe_error(error)}"
                    continue
                result["faithfulness"] = scores.faithfulness
                result["relevance"] = scores.relevance
                result["rationale"] = scores.rationale

    _write_report(results)
    print(f"Relatório salvo em {REPORT_PATH}")
    errors = any(item.get("error") for item in results)
    mismatches = any(
        item.get("encontrou_embasamento") is not None
        and item["encontrou_embasamento"] != item["espera_embasamento"]
        for item in results
    )
    return 1 if errors or mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
