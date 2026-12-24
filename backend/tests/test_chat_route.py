from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.api.routes.chat import consultar_protocolos
from app.schemas.chat import ChatRequest, ChatResponse


class ChatRouteTests(unittest.TestCase):
    def test_context_is_not_sent_to_protocol_search(self) -> None:
        query = "Orientações dos protocolos de hipertensão e diabetes?"
        context = "Município: Herculândia. UBS: 4."
        session = object()
        chunks = [{"conteudo": "Trecho recuperado"}]
        expected = ChatResponse(
            resposta="Resposta de teste.",
            encontrou_embasamento=False,
            nivel_confianca="baixo",
            citacoes=[],
            aviso_clinico="Aviso.",
        )

        with (
            patch(
                "app.api.routes.chat.buscar_protocolos_hibrido",
                new_callable=AsyncMock,
                return_value=chunks,
            ) as search,
            patch(
                "app.api.routes.chat.responder_com_protocolos",
                new_callable=AsyncMock,
                return_value=expected,
            ) as answer,
        ):
            result = asyncio.run(
                consultar_protocolos(
                    ChatRequest(query=query, context=context),
                    session=session,
                )
            )

        self.assertEqual(result, expected)
        search.assert_awaited_once_with(
            query,
            top_k=5,
            session=session,
            search_terms=[],
        )
        answer.assert_awaited_once_with(
            query,
            chunks,
            context=context,
            history=[],
        )


if __name__ == "__main__":
    unittest.main()
