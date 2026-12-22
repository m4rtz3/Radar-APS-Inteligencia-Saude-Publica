from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.services.embeddings import _embed_text


class QueryEmbeddingTests(unittest.TestCase):
    @patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True)
    @patch("app.services.embeddings.genai.Client")
    def test_query_uses_retrieval_task_and_768_dimensions(
        self,
        client_class: unittest.mock.MagicMock,
    ) -> None:
        values = [0.5] * 768
        client = client_class.return_value.__enter__.return_value
        client.models.embed_content.return_value = SimpleNamespace(
            embeddings=[SimpleNamespace(values=values)]
        )

        result = _embed_text("Como tratar hipertensão?")

        self.assertEqual(result, values)
        request = client.models.embed_content.call_args.kwargs
        self.assertEqual(request["model"], "gemini-embedding-001")
        config = request["config"]
        self.assertEqual(config.task_type, "RETRIEVAL_QUERY")
        self.assertEqual(config.output_dimensionality, 768)


if __name__ == "__main__":
    unittest.main()
