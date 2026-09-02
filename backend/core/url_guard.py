"""
Validacao de URL antes de abrir o navegador.

POR QUE ESTE ARQUIVO EXISTE
---------------------------
O AcessiLab abre, a pedido de qualquer visitante, o endereco que o visitante
digitar. Mas quem abre nao e o computador do visitante: e o servidor da
faculdade. Ou seja, o servidor enxerga coisas que a internet nao enxerga --
outras maquinas da rede interna, paineis administrativos, o proprio Redis.

Sem a validacao deste modulo, qualquer pessoa poderia digitar
"http://192.168.0.1" e usar o AcessiLab como sonda da rede da UNIFENAS.
Essa classe de falha se chama SSRF (Server-Side Request Forgery).

Ver PLANO_MELHORIAS.md, Etapa 1.1, e a secao 49 do contexto.md.

O MODULO E DE PROPOSITO INDEPENDENTE
------------------------------------
Nao importa nada do projeto: so biblioteca padrao. Isso o torna facil de
testar, facil de ler e facil de remover se algum dia atrapalhar.
"""

import ipaddress
import socket
import urllib.parse
from dataclasses import dataclass
from typing import List, Optional


# Esquemas aceitos. Qualquer outro (file, javascript, data, ftp, gopher...) e
# recusado -- varios deles sao vetores classicos de leitura de arquivo local.
ESQUEMAS_PERMITIDOS = ("http", "https")

# Portas abaixo de 1024 costumam ser servicos de infraestrutura, nao sites.
# Liberar 80 e 443 cobre a web publica; o resto do intervalo baixo (SSH em 22,
# SMTP em 25, DNS em 53...) fica bloqueado. Acima de 1024 e liberado, porque
# muito site legitimo roda em 8080, 8443, 3000 -- inclusive o proprio AcessiLab,
# que fica na 8081.
PORTAS_BAIXAS_PERMITIDAS = (80, 443)
LIMITE_PORTA_BAIXA = 1024


@dataclass(frozen=True)
class ResultadoValidacao:
    """
    Resposta da validacao.

    `permitido` diz se a analise pode seguir. Quando for False, `codigo` e
    `mensagem` ja vem prontos para virar erro de API -- a mensagem e escrita
    para o usuario final, sem jargao e sem detalhe tecnico.
    """

    permitido: bool
    codigo: str = ""
    mensagem: str = ""
    enderecos_resolvidos: tuple = ()


def _normalizar_ip(ip: ipaddress._BaseAddress):
    """
    Desembrulha enderecos IPv6 que sao so um IPv4 disfarcado.

    Isso importa: "::ffff:127.0.0.1" e um jeito valido de escrever 127.0.0.1
    que passaria batido numa checagem ingenua feita so sobre o texto.
    """
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return ip.ipv4_mapped
        if ip.sixtofour is not None:
            return ip.sixtofour
    return ip


def endereco_e_interno(ip_texto: str) -> bool:
    """
    Diz se um IP pertence a alguma faixa que nao deve ser alcancada a pedido
    de um visitante.

    Cobre, entre outras:
      - 127.0.0.0/8      o proprio servidor
      - 10/8, 172.16/12, 192.168/16   redes privadas (a rede da faculdade)
      - 169.254.0.0/16   link-local, onde ficam endpoints de metadados de nuvem
      - ::1, fc00::/7    equivalentes em IPv6
      - 0.0.0.0          nao especificado
    """
    try:
        ip = _normalizar_ip(ipaddress.ip_address(ip_texto))
    except ValueError:
        # Nao e um IP valido. Quem chama trata isso como falha de resolucao.
        return True

    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _resolver(hostname: str) -> List[str]:
    """
    Descobre todos os IPs de um nome, IPv4 e IPv6.

    Devolve todos de proposito: um nome pode apontar para varios enderecos, e
    basta um deles ser interno para a analise ser perigosa.
    """
    infos = socket.getaddrinfo(hostname, None, proto=socket.IPPROTO_TCP)
    return sorted({info[4][0] for info in infos})


def validar_url_para_analise(url: str, resolver=_resolver) -> ResultadoValidacao:
    """
    Confere se uma URL pode ser aberta pelo navegador do servidor.

    O parametro `resolver` existe apenas para os testes conseguirem simular
    respostas de DNS sem depender de rede. Em producao usa o padrao.
    """
    if not isinstance(url, str) or not url.strip():
        return ResultadoValidacao(
            permitido=False,
            codigo="url_sem_protocolo",
            mensagem="A URL precisa comecar com http:// ou https://.",
        )

    try:
        partes = urllib.parse.urlparse(url.strip())
    except ValueError:
        return ResultadoValidacao(
            permitido=False,
            codigo="url_incompleta",
            mensagem="A URL parece estar incompleta. Confira o endereco e tente novamente.",
        )

    if partes.scheme not in ESQUEMAS_PERMITIDOS:
        return ResultadoValidacao(
            permitido=False,
            codigo="url_sem_protocolo",
            mensagem="A URL precisa comecar com http:// ou https://.",
        )

    if not partes.netloc:
        return ResultadoValidacao(
            permitido=False,
            codigo="url_incompleta",
            mensagem="A URL parece estar incompleta. Confira o endereco e tente novamente.",
        )

    # `hostname` ja vem sem usuario/senha e sem os colchetes do IPv6.
    hostname = partes.hostname

    if not hostname:
        return ResultadoValidacao(
            permitido=False,
            codigo="url_incompleta",
            mensagem="A URL parece estar incompleta. Confira o endereco e tente novamente.",
        )

    # Credenciais embutidas ("http://usuario:senha@host") sao um truque comum
    # para disfarcar o destino real de quem le a URL rapido.
    if partes.username or partes.password:
        return ResultadoValidacao(
            permitido=False,
            codigo="url_bloqueada",
            mensagem=(
                "Nao e possivel analisar enderecos que embutem usuario e senha. "
                "Informe apenas o endereco do site."
            ),
        )

    try:
        porta = partes.port
    except ValueError:
        return ResultadoValidacao(
            permitido=False,
            codigo="url_incompleta",
            mensagem="A porta informada no endereco nao e valida.",
        )

    if porta is not None:
        if porta < LIMITE_PORTA_BAIXA and porta not in PORTAS_BAIXAS_PERMITIDAS:
            return ResultadoValidacao(
                permitido=False,
                codigo="url_bloqueada",
                mensagem=(
                    "Este endereco aponta para uma porta que nao e usada por sites. "
                    "Informe um endereco de site comum."
                ),
            )

    try:
        enderecos = resolver(hostname)
    except Exception:
        return ResultadoValidacao(
            permitido=False,
            codigo="dominio_nao_encontrado",
            mensagem=(
                "Nao encontramos esse endereco na internet. "
                "Confira se o site esta escrito corretamente."
            ),
        )

    if not enderecos:
        return ResultadoValidacao(
            permitido=False,
            codigo="dominio_nao_encontrado",
            mensagem=(
                "Nao encontramos esse endereco na internet. "
                "Confira se o site esta escrito corretamente."
            ),
        )

    for endereco in enderecos:
        if endereco_e_interno(endereco):
            return ResultadoValidacao(
                permitido=False,
                codigo="url_bloqueada",
                mensagem=(
                    "So e possivel analisar sites publicos da internet. "
                    "Enderecos de rede interna nao podem ser analisados."
                ),
                enderecos_resolvidos=tuple(enderecos),
            )

    return ResultadoValidacao(
        permitido=True,
        enderecos_resolvidos=tuple(enderecos),
    )


def descrever_limitacao_conhecida() -> str:
    """
    Limitacao registrada de proposito, para nao virar surpresa depois.

    Entre o momento em que este modulo resolve o nome e o momento em que o
    navegador abre a pagina, o DNS e consultado de novo. Um servidor DNS
    hostil poderia responder um IP publico na primeira vez e um IP interno na
    segunda (a tecnica se chama "DNS rebinding").

    Fechar isso exige forcar o navegador a usar o IP ja aprovado, o que o
    Playwright nao oferece de forma simples. Como defesa adicional, o
    analisador confere tambem a URL final depois dos redirecionamentos.

    Para o contexto deste projeto -- TCC, servidor da faculdade, sem dados
    sensiveis armazenados -- a protecao atual e proporcional.
    """
    return (
        "Resolucao dupla de DNS (rebinding) nao e coberta; ver docstring "
        "de descrever_limitacao_conhecida em core/url_guard.py."
    )
