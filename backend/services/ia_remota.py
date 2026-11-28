"""
O assistente de IA dentro do aplicativo para Windows.

POR QUE A PERGUNTA VAI PARA O SERVIDOR
--------------------------------------
O aplicativo roda no computador de quem o baixou. Qualquer coisa que vai
dentro dele -- inclusive uma chave de API -- pode ser tirada de la por quem
souber procurar. A chave do Gemini e pessoal do dono do projeto e tem cota;
coloca-la no programa seria entregar o cartao junto com ele.

Entao o aplicativo faz a analise sozinho e, para a IA, pergunta ao servidor do
AcessiLab, que e onde a chave mora. O servidor aplica a ele o mesmo limite de
uso de qualquer visitante, e o cache de respostas continua sendo um so.

Sem internet, ou com o servidor fora do ar, so o assistente para. A analise
nao depende disto.

Sem biblioteca nova de proposito: `urllib` da biblioteca padrao faz um POST,
e e isso que precisamos.
"""

import asyncio
import json
import urllib.error
import urllib.request

from core.config import settings
from core.logging_config import get_logger


logger = get_logger("IA remota")

# Maior que o teto do servidor para o Gemini (30s): numa demora, quem responde
# e o servidor, com a mensagem amigavel dele. Menor que o do frontend (45s),
# para a mensagem daqui chegar antes de a tela desistir.
TEMPO_MAXIMO_S = 40

MENSAGEM_SEM_SERVIDOR = (
    "O assistente precisa de internet para responder, e nao conseguimos falar "
    "com o servidor do AcessiLab agora. A analise continua funcionando "
    "normalmente neste computador."
)

MENSAGEM_NAO_CONFIGURADO = (
    "O assistente de IA nao esta disponivel nesta copia do aplicativo. "
    "A analise continua funcionando normalmente."
)


def _postar(url: str, corpo: dict, tempo_maximo_s: float):
    """
    Faz o POST e devolve (codigo HTTP, corpo ja lido como JSON).

    Erro HTTP com corpo JSON (o 429 do limite de uso, por exemplo) volta como
    resposta normal: a mensagem dele ja e a certa para mostrar.
    """
    pedido = urllib.request.Request(
        url,
        data=json.dumps(corpo).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(pedido, timeout=tempo_maximo_s) as resposta:
            return resposta.status, json.loads(resposta.read().decode("utf-8"))
    except urllib.error.HTTPError as erro:
        return erro.code, json.loads(erro.read().decode("utf-8"))


async def repassar_pergunta(mensagem: str, postar=_postar):
    """
    Manda a pergunta ao servidor e devolve (codigo HTTP, corpo).

    O corpo tem o mesmo formato do /chat do servidor, para a tela nao precisar
    saber de onde a resposta veio. `postar` existe para os testes trocarem a
    rede por um duble.
    """
    if not settings.url_servidor_acessilab:
        logger.error("URL_SERVIDOR_ACESSILAB vazio: o aplicativo nao sabe a quem perguntar.")
        return 200, {"resposta": {"status": "erro", "mensagem": MENSAGEM_NAO_CONFIGURADO}}

    destino = settings.url_servidor_acessilab.rstrip("/") + "/chat"

    try:
        codigo, corpo = await asyncio.to_thread(
            postar, destino, {"mensagem": mensagem}, TEMPO_MAXIMO_S
        )
    except Exception as erro:
        # Sem rede, servidor fora, resposta que nao e JSON: para a pessoa e
        # tudo a mesma coisa. O motivo fica no log.
        logger.warning(f"Servidor da IA nao respondeu: {type(erro).__name__}: {erro}")
        return 200, {"resposta": {"status": "erro", "mensagem": MENSAGEM_SEM_SERVIDOR}}

    if not isinstance(corpo, dict):
        logger.warning(f"Servidor da IA respondeu algo inesperado (HTTP {codigo}).")
        return 200, {"resposta": {"status": "erro", "mensagem": MENSAGEM_SEM_SERVIDOR}}

    return codigo, corpo
