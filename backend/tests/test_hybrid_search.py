from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import AsyncSession


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.services.hybrid_search import buscar_protocolos_hibrido


class _Result:
    def mappings(self) -> _Result:
        return self

    def all(self) -> list[dict[str, object]]:
        return []


class HybridSearchTests(unittest.TestCase):
    def test_topic_terms_are_normalized_without_extra_embedding_calls(self) -> None:
        query = "Orientações para hipertensão e diabetes"
        session = AsyncSession()

        with (
            patch(
                "app.services.hybrid_search.gerar_embedding",
                new_callable=AsyncMock,
                return_value=[0.25] * 768,
            ) as embed,
            patch.object(
                session,
                "execute",
                new_callable=AsyncMock,
                return_value=_Result(),
            ) as execute,
        ):
            asyncio.run(
                buscar_protocolos_hibrido(
                    query,
                    top_k=10,
                    session=session,
                    search_terms=[" hipertensão ", "diabetes", "diabetes", ""],
                )
            )

        embed.assert_awaited_once_with(query)
        params = execute.await_args.args[1]
        self.assertEqual(params["search_terms"], ["hipertensão", "diabetes"])
        self.assertEqual(params["top_k"], 10)


if __name__ == "__main__":
    unittest.main()
