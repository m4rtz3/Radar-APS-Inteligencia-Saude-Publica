from __future__ import annotations

import sys
import unittest
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

from download_ms_protocols import _ministry_download_url


class MinistryDownloadUrlTests(unittest.TestCase):
    def test_selects_attachment_from_official_ministry_page(self) -> None:
        page_url = "https://www.gov.br/saude/pt-br/assuntos/pcdt/a/asma/view"
        page_html = (
            '<a href="https://www.gov.br/saude/pt-br/assuntos/pcdt/a/asma/'
            '@@download/file">Asma.pdf</a>'
        )

        result = _ministry_download_url(page_url, page_html)

        self.assertEqual(
            result,
            "https://www.gov.br/saude/pt-br/assuntos/pcdt/a/asma/@@download/file",
        )

    def test_rejects_external_attachment(self) -> None:
        page_url = "https://www.gov.br/saude/pt-br/assuntos/pcdt/a/asma/view"
        page_html = '<a href="https://example.com/protocol.pdf/@@download/file">PDF</a>'

        with self.assertRaisesRegex(RuntimeError, "Nenhum anexo"):
            _ministry_download_url(page_url, page_html)


if __name__ == "__main__":
    unittest.main()
