"""
Captura da pagina analisada, com a posicao de cada problema.

POR QUE ESTE ARQUIVO EXISTE
---------------------------
Pedido do dono do projeto: mostrar o site analisado ao lado do relatorio, com
os elementos problematicos marcados, como o WAVE faz.

O caminho obvio -- colocar o site dentro de um `iframe` -- nao serve, por dois
motivos independentes:

1. A maioria dos sites recusa ser embutida (X-Frame-Options, CSP
   frame-ancestors). O navegador obedece e mostra um quadrado vazio.
2. Mesmo que aceitasse, a politica de mesma origem impediria desenhar por cima.
   Ou seja, marcar os elementos -- a parte principal do pedido -- seria
   impossivel.

Entao: tiramos uma FOTO da pagina e devolvemos, junto, a posicao de cada
elemento com problema. O frontend desenha os retangulos sobre a imagem, na
propria pagina do AcessiLab, onde nao ha restricao nenhuma.

A SUTILEZA QUE QUASE ESTRAGA TUDO
---------------------------------
Durante a analise, imagens e fontes ficam bloqueadas para economizar recursos
do servidor. Uma foto tirada nesse estado sai errada: pagina sem imagens, com
as fontes trocadas. Inutil como referencia visual.

Nao da para simplesmente desbloquear: isso muda como a pagina e desenhada, e
regras do AxeCore que dependem de renderizacao (contraste de cor, por exemplo)
mudariam de resultado -- invalidando os numeros publicados nos documentos
academicos. Ver o aviso no topo do PLANO_MELHORIAS.md.

A saida e uma SEGUNDA passada: depois que o AxeCore ja rodou e o resultado ja
esta calculado, a pagina e recarregada com tudo liberado, so para a foto. A
analise em si permanece byte a byte a mesma.

Como as imagens ocupam espaco, o layout da segunda passada e diferente do da
primeira -- por isso as posicoes tambem sao medidas na segunda, e nao na
primeira. Os elementos sao os mesmos; o que muda e onde eles estao na tela.
"""

import asyncio
import time
from pathlib import Path

from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from core.config import settings
from core.logging_config import get_logger
from core.url_guard import validar_url_para_analise


logger = get_logger("Captura")

# Fica dentro de backend/, que o Docker Compose monta tanto no container da API
# quanto no do worker -- e assim o worker escreve e a API consegue servir.
#
# O aplicativo troca por uma pasta do usuario: a pasta do programa pode nao
# aceitar escrita (ver PASTA_CAPTURAS em core/config.py).
PASTA_CAPTURAS = (
    Path(settings.pasta_capturas)
    if settings.pasta_capturas
    else Path(__file__).resolve().parent.parent / "capturas"
)


def caminho_da_captura(ticket_id: str) -> Path:
    """
    Monta o caminho do arquivo de uma analise.

    O ticket vem de fora, entao e higienizado: so aceitamos os caracteres de um
    UUID. Sem isso, um ticket como "../../etc/senha" escreveria fora da pasta.
    """
    seguro = "".join(c for c in str(ticket_id) if c.isalnum() or c in "-_")[:64]

    if not seguro:
        raise ValueError("Identificador de captura invalido.")

    return PASTA_CAPTURAS / f"{seguro}.png"


# JavaScript que roda dentro da pagina analisada para medir os elementos.
#
# Usa getBoundingClientRect() somado ao scroll da janela, o que da coordenadas
# em relacao ao DOCUMENTO inteiro -- que e o mesmo sistema da captura de pagina
# inteira. Usar as coordenadas da janela deslocaria tudo assim que a pagina
# rolasse.
_MEDIR_ELEMENTOS = """
(seletores) => {
    const medidas = {};

    for (const [chave, seletor] of Object.entries(seletores)) {
        let elemento = null;

        try {
            elemento = document.querySelector(seletor);
        } catch (e) {
            continue;   // seletor que o navegador nao aceita
        }

        if (!elemento) continue;

        const r = elemento.getBoundingClientRect();

        // Elemento invisivel, de tamanho zero ou fora do fluxo nao tem
        // retangulo para desenhar. Parte das violacoes e assim mesmo:
        // atributo faltando, campo escondido, estrutura do documento.
        if (r.width <= 0 || r.height <= 0) continue;

        medidas[chave] = {
            x: Math.round(r.left + window.scrollX),
            y: Math.round(r.top + window.scrollY),
            largura: Math.round(r.width),
            altura: Math.round(r.height),
        };
    }

    return {
        medidas,
        pagina: {
            largura: Math.round(document.documentElement.scrollWidth),
            altura: Math.round(document.documentElement.scrollHeight),
        },
    };
}
"""


def montar_seletores(violacoes: list) -> tuple:
    """
    Extrai de cada violacao o seletor CSS que o AxeCore ja devolve.

    A chave e "<id da regra>#<posicao>", montada exatamente como no relatorio
    (ver analyzer_service), para o frontend conseguir ligar cada retangulo ao
    item correspondente da lista.

    Devolve (seletores, descricoes): o primeiro para medir na pagina, o segundo
    com gravidade e nome da regra, que viram o rotulo do retangulo.
    """
    seletores = {}
    descricoes = {}
    posicao = 0

    for violacao in violacoes:
        impacto_da_regra = violacao.get("impact") or "minor"

        for no in violacao.get("nodes", []):
            chave = f"{violacao['id']}#{posicao}"
            alvo = no.get("target") or []

            # `target` e uma lista; com mais de um item, o alvo esta dentro de
            # um iframe, que nao conseguimos medir a partir da pagina principal.
            if len(alvo) == 1 and isinstance(alvo[0], str):
                seletores[chave] = alvo[0]
                descricoes[chave] = {
                    "regra": violacao["id"],
                    "impacto": no.get("impact") or impacto_da_regra,
                }

            posicao += 1

    return seletores, descricoes


async def capturar_pagina_marcada(page, url: str, violacoes: list, ticket_id: str):
    """
    Recarrega a pagina com tudo liberado, mede os elementos e tira a foto.

    Devolve um dicionario pronto para o frontend, ou None se nao der. Nunca
    levanta excecao: a captura e um extra, e falhar nela nao pode custar o
    relatorio que ja esta pronto.
    """
    if not settings.captura_ativa:
        return None

    inicio = time.time()

    try:
        # Libera imagens e fontes -- so agora, com o AxeCore ja executado.
        #
        # CUIDADO: nao basta remover o interceptador. Ele nao servia so para
        # bloquear recursos pesados; ele tambem barra redirecionamento para
        # endereco de rede interna (a protecao contra SSRF da Etapa 1.1).
        # Removê-lo por completo abriria de volta o buraco que aquela etapa
        # fechou, justamente numa segunda visita a mesma pagina.
        #
        # Entao trocamos por um interceptador que libera TODO recurso mas
        # mantem a checagem de destino.
        await page.unroute("**/*")

        async def apenas_checar_destino(route):
            requisicao = route.request

            if requisicao.is_navigation_request():
                checagem = await asyncio.to_thread(
                    validar_url_para_analise,
                    requisicao.url,
                    modo_aplicativo=settings.modo_aplicativo,
                )

                if not checagem.permitido:
                    logger.warning(
                        f"Captura abortada: a pagina tentou ir para {requisicao.url}"
                    )
                    await route.abort()
                    return

            await route.continue_()

        await page.route("**/*", apenas_checar_destino)

        t_passo = time.time()
        await page.reload(wait_until="load", timeout=settings.analysis_timeout_ms)
        t_recarga = time.time() - t_passo

        # Espera as imagens preguicosas e as fontes assentarem.
        #
        # Isto era um `wait_for_timeout(1200)` -- um sono fixo de 1,2 segundo,
        # pago inteiro em toda analise, acertasse ou nao. Numa pagina leve o
        # trabalho acabava em 300ms e o resto era espera pura; numa pesada,
        # 1,2s podia nao bastar.
        #
        # `networkidle` espera a rede ficar quieta por meio segundo, que e o
        # sinal de que as imagens terminaram de chegar -- e devolve assim que
        # isso acontece. O teto continua sendo 1,2s: em pagina que nunca fica
        # quieta (anuncio, telemetria, chat ao vivo) o comportamento e o mesmo
        # de antes, e seguimos em frente.
        t_passo = time.time()
        try:
            await page.wait_for_load_state("networkidle", timeout=1200)
        except PlaywrightTimeoutError:
            pass
        t_espera = time.time() - t_passo

        t_passo = time.time()
        seletores, descricoes = montar_seletores(violacoes)
        medicao = await page.evaluate(_MEDIR_ELEMENTOS, seletores)
        t_medicao = time.time() - t_passo

        pagina = medicao["pagina"]
        altura_real = pagina["altura"]
        altura_limitada = min(altura_real, settings.captura_altura_maxima_px)

        PASTA_CAPTURAS.mkdir(parents=True, exist_ok=True)
        destino = caminho_da_captura(ticket_id)

        t_passo = time.time()

        if altura_real > altura_limitada:
            # Pagina muito longa: fotografa so o comeco. Melhor uma foto
            # parcial do que estourar a memoria do servidor.
            await page.screenshot(
                path=str(destino),
                clip={"x": 0, "y": 0, "width": pagina["largura"], "height": altura_limitada},
            )
        else:
            await page.screenshot(path=str(destino), full_page=True)

        t_foto = time.time() - t_passo

        tamanho_kb = destino.stat().st_size / 1024

        # Retangulos que ficaram fora da parte fotografada nao servem.
        marcas = [
            {"chave": chave, **caixa, **descricoes.get(chave, {})}
            for chave, caixa in medicao["medidas"].items()
            if caixa["y"] < altura_limitada
        ]

        # O tempo passo a passo, e nao so o total: sem isto nao ha como saber,
        # olhando o log do servidor, se a lentidao de uma analise foi a rede do
        # site alvo, a foto, ou a medicao dos elementos.
        logger.info(
            f"Captura pronta: {pagina['largura']}x{altura_limitada}px, "
            f"{tamanho_kb:.0f} KB, {len(marcas)} marcacoes "
            f"({time.time() - inicio:.1f}s | recarga {t_recarga:.2f}s + "
            f"espera {t_espera:.2f}s + medicao {t_medicao:.2f}s + foto {t_foto:.2f}s)"
        )

        return {
            "disponivel": True,
            "largura": pagina["largura"],
            "altura": altura_limitada,
            "cortada": altura_real > altura_limitada,
            "marcas": marcas,
            # Nem toda violacao tem lugar na tela: atributo faltando, campo
            # escondido, regra de estrutura. O frontend precisa dizer isso, ou
            # parece que sumiu erro.
            "elementos_sem_posicao": max(len(seletores) - len(marcas), 0),
        }

    except Exception as erro:
        logger.warning(f"Nao foi possivel capturar a pagina: {erro}")
        return None


def limpar_capturas_antigas() -> int:
    """
    Apaga capturas vencidas. Devolve quantas removeu.

    Sem isso o disco enche em silencio -- do tipo que so aparece quando o
    servidor para. Chamado no inicio de cada analise, que e barato o bastante.
    """
    if not PASTA_CAPTURAS.exists():
        return 0

    limite = time.time() - (settings.captura_validade_horas * 3600)
    removidas = 0

    try:
        for arquivo in PASTA_CAPTURAS.glob("*.png"):
            try:
                if arquivo.stat().st_mtime < limite:
                    arquivo.unlink()
                    removidas += 1
            except OSError:
                continue
    except Exception as erro:
        logger.warning(f"Falha ao limpar capturas antigas: {erro}")

    if removidas:
        logger.info(f"{removidas} captura(s) vencida(s) removida(s).")

    return removidas
