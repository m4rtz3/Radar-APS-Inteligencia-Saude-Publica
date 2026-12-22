from __future__ import annotations

import os
import sys
import unittest
import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.chat import ChatResponse, CitacaoProtocolo
from app.services.rag_agent import _generate_response, responder_com_protocolos


class RagAgentTests(unittest.TestCase):
    @patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True)
    @patch("app.services.rag_agent.genai.Client")
    def test_uses_json_schema_api_field_for_structured_response(
        self,
        client_class: unittest.mock.MagicMock,
    ) -> None:
        expected = ChatResponse(
            resposta="Resposta de teste.",
            encontrou_embasamento=False,
            nivel_confianca="baixo",
            citacoes=[],
            aviso_clinico="Aviso.",
        )
        client = client_class.return_value.__enter__.return_value
        client.models.generate_content.return_value = SimpleNamespace(
            parsed=expected.model_dump(),
            text=None,
        )

        result = _generate_response(
            "Pergunta de teste",
            [],
            context="UBS: 4.",
        )

        self.assertEqual(result, expected)
        request = client.models.generate_content.call_args.kwargs
        self.assertEqual(request["model"], "gemini-3.5-flash-lite")
        self.assertIn("Pergunta de teste", request["contents"])
        self.assertIn("Contexto municipal (não é fonte clínica)", request["contents"])
        self.assertIn("UBS: 4.", request["contents"])
        config = request["config"]
        serialized_config = config.model_dump(
            mode="json",
            by_alias=True,
            exclude_none=True,
        )
        self.assertIn("responseJsonSchema", serialized_config)
        self.assertNotIn("responseSchema", serialized_config)
        self.assertEqual(
            serialized_config["responseJsonSchema"],
            ChatResponse.model_json_schema(),
        )

    def test_duplicate_citations_are_collapsed_by_source_page(self) -> None:
        citation = CitacaoProtocolo(
            documento="diabetes_tipo_2",
            capitulo="1. INTRODUÇÃO",
            pagina="2-4",
            trecho_literal="Acompanhamento da pessoa com diabetes.",
        )
        response = ChatResponse(
            resposta="Resposta fundamentada.",
            encontrou_embasamento=True,
            nivel_confianca="alto",
            citacoes=[citation, citation],
            aviso_clinico="Aviso.",
        )
        chunks = [
            {
                "documento": "diabetes_tipo_2",
                "capitulo": "1. INTRODUÇÃO",
                "pagina_inicial": 2,
                "pagina_final": 4,
                "conteudo": "Acompanhamento da pessoa com diabetes.",
            }
        ]

        with patch(
            "app.services.rag_agent._generate_response",
            return_value=response,
        ):
            result = asyncio.run(
                responder_com_protocolos("Pergunta", chunks)
            )

        self.assertEqual(len(result.citacoes), 1)


if __name__ == "__main__":
    unittest.main()
