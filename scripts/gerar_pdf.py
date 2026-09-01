"""
Gera o PDF de ENTENDA_AS_MELHORIAS.html.

Por que existe: o documento e feito para ser lido no onibus e guardado no Google
Drive. HTML nao serve para isso; PDF serve.

Como funciona: usa o Chromium do Playwright (que o projeto ja instala para a
analise de acessibilidade) para imprimir a pagina exatamente como ela e, com as
fontes reais, os diagramas e as cores. E a mesma engine do Chrome, entao o que
voce ve no navegador e o que sai no papel.

USO
    cd backend
    .venv\\Scripts\\python.exe ..\\scripts\\gerar_pdf.py

REQUISITOS
    O Chromium do Playwright precisa estar baixado uma vez:
    .venv\\Scripts\\python.exe -m playwright install chromium
"""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


RAIZ = Path(__file__).resolve().parent.parent
ENTRADA = RAIZ / "ENTENDA_AS_MELHORIAS.html"
SAIDA = RAIZ / "ENTENDA_AS_MELHORIAS.pdf"


def gerar() -> int:
    if not ENTRADA.exists():
        print(f"ERRO: nao encontrei {ENTRADA}")
        return 1

    with sync_playwright() as p:
        navegador = p.chromium.launch()

        try:
            # colorScheme="light" evita que a preferencia do sistema deixe o PDF escuro.
            contexto = navegador.new_context(color_scheme="light")
            pagina = contexto.new_page()

            pagina.goto(ENTRADA.as_uri(), wait_until="networkidle")

            # As fontes do Google Fonts sao baixadas em segundo plano. Sem esperar,
            # o PDF sai com a fonte de reserva e o espacamento muda.
            pagina.evaluate("() => document.fonts.ready")

            # O glossario e uma sanfona (<details>). No papel precisa estar tudo
            # aberto, senao o PDF sai com 14 titulos e nenhum conteudo.
            abertos = pagina.evaluate(
                """() => {
                    const lista = document.querySelectorAll('details');
                    lista.forEach(d => d.open = true);
                    return lista.length;
                }"""
            )
            print(f"  {abertos} blocos do glossario abertos para impressao")

            pagina.emulate_media(media="print")

            pagina.pdf(
                path=str(SAIDA),
                format="A4",
                print_background=True,
                prefer_css_page_size=True,
                display_header_footer=True,
                header_template="<div></div>",
                footer_template=(
                    '<div style="width:100%;font-size:7.5pt;color:#7A8A8D;'
                    'font-family:sans-serif;padding:0 15mm;display:flex;'
                    'justify-content:space-between;">'
                    "<span>Melhorias do AcessiLab</span>"
                    '<span class="pageNumber"></span>'
                    "</div>"
                ),
            )
        finally:
            navegador.close()

    tamanho_kb = SAIDA.stat().st_size / 1024
    print(f"  PDF gerado: {SAIDA.name} ({tamanho_kb:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(gerar())
