"""Download a curated set of Ministry of Health clinical protocols."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data-pipeline" / "raw" / "protocolos"
REQUEST_TIMEOUT = 60
USER_AGENT = "RadarAPS protocol downloader"
MINISTRY_PAGE_PREFIX = "/saude/pt-br/assuntos/pcdt/"

PROTOCOL_PAGES = (
    (
        "asma.pdf",
        "https://www.gov.br/saude/pt-br/assuntos/pcdt/a/asma/view",
    ),
    (
        "infeccoes_sexualmente_transmissiveis.pdf",
        "https://www.gov.br/saude/pt-br/assuntos/pcdt/a/"
        "atencao-integral-as-pessoas-com-infeccoes-sexualmente-transmissiveis/view",
    ),
    (
        "diabetes_tipo_1.pdf",
        "https://www.gov.br/saude/pt-br/assuntos/pcdt/d/diabete-melito-tipo-1/view",
    ),
    (
        "diabetes_tipo_2.pdf",
        "https://www.gov.br/saude/pt-br/assuntos/pcdt/d/"
        "diabete-melito-tipo-2.pdf/view",
    ),
    (
        "dislipidemia.pdf",
        "https://www.gov.br/saude/pt-br/assuntos/pcdt/d/dislipidemia/view",
    ),
    (
        "dpoc.pdf",
        "https://www.gov.br/saude/pt-br/assuntos/pcdt/d/"
        "doenca-pulmonar-obstrutiva-cronica/view",
    ),
    (
        "hanseniase.pdf",
        "https://www.gov.br/saude/pt-br/assuntos/pcdt/h/hanseniase/view",
    ),
    (
        "hipertensao_arterial.pdf",
        "https://www.gov.br/saude/pt-br/assuntos/pcdt/h/"
        "hipertensao-arterial-sistemica.pdf/view",
    ),
    (
        "insuficiencia_cardiaca_fer.pdf",
        "https://www.gov.br/saude/pt-br/assuntos/pcdt/i/"
        "insuficiencia-cardiaca-com-fracao-de-ejecao-reduzida/view",
    ),
    (
        "tabagismo.pdf",
        "https://www.gov.br/saude/pt-br/assuntos/pcdt/t/tabagismo/view",
    ),
)

# Cadernos de Atenção Básica, Linhas de Cuidado e Manuais oficiais (PDF direto).
# Preencha apenas com URLs oficiais verificadas de gov.br ou saude.gov.br.
DIRECT_PROTOCOL_PDFS: tuple[tuple[str, str], ...] = ()


class _DownloadLinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        if tag.lower() != "a":
            return
        href = dict(attrs).get("href")
        if href and "@@download/file" in href:
            self.links.append(href)


def _is_official_health_url(url: str) -> bool:
    hostname = (urlparse(url).hostname or "").lower()
    return hostname in {"gov.br", "saude.gov.br"} or hostname.endswith(
        (".gov.br", ".saude.gov.br")
    )


def _ministry_download_url(page_url: str, page_html: str) -> str:
    parsed_page = urlparse(page_url)
    if (
        parsed_page.hostname != "www.gov.br"
        or not parsed_page.path.startswith(MINISTRY_PAGE_PREFIX)
    ):
        raise ValueError(f"Página não pertence ao catálogo do Ministério: {page_url}")

    parser = _DownloadLinkParser()
    parser.feed(page_html)
    for href in parser.links:
        download_url = urljoin(page_url, href)
        parsed_download = urlparse(download_url)
        if (
            parsed_download.hostname == "www.gov.br"
            and parsed_download.path.startswith(MINISTRY_PAGE_PREFIX)
        ):
            return download_url

    raise RuntimeError(f"Nenhum anexo para download encontrado em {page_url}.")


def _read_official_page(url: str) -> tuple[str, str]:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
        final_url = response.geturl()
        if not _is_official_health_url(final_url):
            raise ValueError(f"Redirecionamento para domínio não oficial: {final_url}")
        encoding = response.headers.get_content_charset() or "utf-8"
        return final_url, response.read().decode(encoding)


def _download_pdf(url: str, destination: Path) -> None:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    temporary_path = destination.with_name(destination.name + ".part")
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            final_url = response.geturl()
            if not _is_official_health_url(final_url):
                raise ValueError(
                    f"Redirecionamento para domínio não oficial: {final_url}"
                )
            with temporary_path.open("wb") as output:
                signature = response.read(5)
                if signature != b"%PDF-":
                    raise ValueError(
                        f"O endereço não retornou um PDF válido: {final_url}"
                    )
                output.write(signature)
                while block := response.read(1024 * 1024):
                    output.write(block)
        temporary_path.replace(destination)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def _ensure_existing_or_download(
    filename: str,
    download_url: str,
    force: bool,
) -> bool:
    destination = RAW_DIR / filename
    if destination.exists() and not force:
        with destination.open("rb") as existing_file:
            if existing_file.read(5) != b"%PDF-":
                raise ValueError(
                    f"{destination} existe, mas não é um PDF válido. "
                    "Remova-o ou execute novamente com --force."
                )
        print(f"Já existe: {filename}")
        return False

    _download_pdf(download_url, destination)
    print(f"Baixado: {filename}")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Baixa protocolos de APS do catálogo oficial do Ministério da Saúde."
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="substitui PDFs já baixados por cópias atuais do catálogo",
    )
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    downloaded = 0

    for filename, page_url in PROTOCOL_PAGES:
        destination = RAW_DIR / filename
        if destination.exists() and not args.force:
            with destination.open("rb") as existing_file:
                if existing_file.read(5) != b"%PDF-":
                    raise ValueError(
                        f"{destination} existe, mas não é um PDF válido. "
                        "Remova-o ou execute novamente com --force."
                    )
            print(f"Já existe: {filename}")
            continue

        final_page_url, page_html = _read_official_page(page_url)
        download_url = _ministry_download_url(final_page_url, page_html)
        _download_pdf(download_url, destination)
        print(f"Baixado: {filename}")
        downloaded += 1

    for filename, pdf_url in DIRECT_PROTOCOL_PDFS:
        if _ensure_existing_or_download(filename, pdf_url, args.force):
            downloaded += 1

    total_configured = len(PROTOCOL_PAGES) + len(DIRECT_PROTOCOL_PDFS)
    print(
        f"Concluído: {downloaded} PDF(s) baixado(s) em {RAW_DIR} "
        f"({total_configured} protocolos selecionados)."
    )


if __name__ == "__main__":
    main()