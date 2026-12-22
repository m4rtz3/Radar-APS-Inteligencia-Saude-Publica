from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


SCRIPT_PATH = (
    Path(__file__).resolve().parents[1] / "scripts" / "02_ingest_pdfs.py"
)
SPEC = importlib.util.spec_from_file_location("ingest_pdfs", SCRIPT_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Não foi possível carregar {SCRIPT_PATH}.")
INGEST_PDFS = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = INGEST_PDFS
SPEC.loader.exec_module(INGEST_PDFS)


class _FakeModels:
    def __init__(self, error: Exception | None = None) -> None:
        self.request: dict[str, object] | None = None
        self.error = error

    def embed_content(self, **request: object) -> SimpleNamespace:
        self.request = request
        if self.error is not None:
            raise self.error
        contents = request["contents"]
        return SimpleNamespace(
            embeddings=[
                SimpleNamespace(values=[0.25] * INGEST_PDFS.EMBEDDING_DIMENSION)
                for _ in contents
            ]
        )


class PdfEmbeddingTests(unittest.TestCase):
    def test_retry_delay_respects_server_retry_after(self) -> None:
        delay = INGEST_PDFS._retry_delay_seconds(
            Exception("Please retry in 37.340248375s."),
            attempt=1,
        )

        self.assertAlmostEqual(delay, 38.340248375)

    def test_long_sections_use_larger_chunks_to_reduce_embedding_count(self) -> None:
        sections = [
            {
                "text": "palavra " * 900,
                "page": 1,
                "section": "Seção",
            }
        ]

        chunks = INGEST_PDFS._make_chunks(
            "00000000-0000-0000-0000-000000000001",
            sections,
        )

        self.assertGreater(len(chunks[0]["conteudo"]), 2400)
        self.assertTrue(
            all(
                len(chunk["conteudo"]) <= INGEST_PDFS.CHUNK_SIZE
                for chunk in chunks
            )
        )

    def test_batch_uses_document_retrieval_task_and_768_dimensions(self) -> None:
        models = _FakeModels()
        client = SimpleNamespace(models=models)

        embeddings = INGEST_PDFS._embed_batch(client, ["chunk one", "chunk two"])

        self.assertEqual(len(embeddings), 2)
        self.assertTrue(
            all(
                len(embedding) == INGEST_PDFS.EMBEDDING_DIMENSION
                for embedding in embeddings
            )
        )
        self.assertIsNotNone(models.request)
        self.assertEqual(models.request["model"], "gemini-embedding-001")
        config = models.request["config"]
        self.assertEqual(config.task_type, "RETRIEVAL_DOCUMENT")
        self.assertEqual(config.output_dimensionality, 768)

    def test_daily_quota_error_is_not_retried(self) -> None:
        class DailyQuotaError(Exception):
            status_code = 429
            code = "RESOURCE_EXHAUSTED"

        models = _FakeModels(
            DailyQuotaError("Embed content requests per day limit exceeded")
        )
        client = SimpleNamespace(models=models)

        with patch.object(INGEST_PDFS.time, "sleep") as sleep:
            with self.assertRaisesRegex(DailyQuotaError, "per day limit exceeded"):
                INGEST_PDFS._embed_batch(client, ["chunk"])

        self.assertEqual(models.request["model"], "gemini-embedding-001")
        sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
