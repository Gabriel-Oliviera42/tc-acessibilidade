"""
Limite de uso por visitante.

POR QUE ESTE ARQUIVO EXISTE
---------------------------
O AcessiLab fica numa porta publica. Sem freio nenhum, duas coisas ruins sao
faceis demais:

1. Cada analise abre um Chromium inteiro. Um script pedindo centenas de
   analises seguidas consome toda a memoria do servidor da faculdade, que e
   compartilhado.
2. Cada mensagem do chat gasta cota da chave pessoal do Gemini. Alguem pode
   zerar essa cota de proposito, ou sem querer, e o chat para de funcionar.

Ver PLANO_MELHORIAS.md, Etapa 1.2.

POR QUE NAO USA REDIS
---------------------
Seria possivel contar no Redis, que ja existe no projeto. Mas isso faria o
limite depender de um servico externo justamente para uma protecao que precisa
funcionar sempre -- inclusive quando o Redis estiver fora do ar. Como a API
roda num processo unico, contar em memoria e suficiente, nao adiciona
dependencia e nao adiciona modo de falha.

Se um dia a API rodar com varios processos, cada um teria seu proprio contador
e o limite efetivo seria multiplicado pelo numero de processos. Nesse dia, a
troca certa e mover a contagem para o Redis.
"""

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Deque, Dict, Optional


@dataclass(frozen=True)
class Veredito:
    """Resposta do limitador."""

    permitido: bool
    tentativas_restantes: int = 0
    segundos_para_liberar: int = 0


class LimitadorDeUso:
    """
    Janela deslizante simples.

    Guarda o horario de cada pedido recente por identificador e conta quantos
    cabem na janela. "Deslizante" significa que a contagem sempre olha os
    ultimos N segundos, e nao blocos fixos de relogio -- assim ninguem consegue
    disparar o dobro do limite virando o minuto.
    """

    def __init__(self, maximo: int, janela_segundos: int, nome: str = "") -> None:
        if maximo < 1:
            raise ValueError("O limite precisa ser de pelo menos 1 pedido.")
        if janela_segundos < 1:
            raise ValueError("A janela precisa ter pelo menos 1 segundo.")

        self.maximo = maximo
        self.janela_segundos = janela_segundos
        self.nome = nome

        self._registros: Dict[str, Deque[float]] = defaultdict(deque)
        # A API e assincrona, mas o handler roda em threads: o cadeado evita
        # duas requisicoes contarem em cima uma da outra.
        self._cadeado = threading.Lock()

    def _limpar_antigos(self, fila: Deque[float], agora: float) -> None:
        limite = agora - self.janela_segundos
        while fila and fila[0] <= limite:
            fila.popleft()

    def verificar(self, identificador: str, agora: Optional[float] = None) -> Veredito:
        """
        Conta mais um pedido para `identificador` e diz se ele pode passar.

        Chamar este metodo JA registra a tentativa quando ela e permitida.
        Quando e recusada, nada e registrado -- senao quem insiste ficaria
        preso para sempre, empurrando a janela para frente a cada tentativa.
        """
        agora = time.monotonic() if agora is None else agora

        with self._cadeado:
            fila = self._registros[identificador]
            self._limpar_antigos(fila, agora)

            if len(fila) >= self.maximo:
                espera = int(self.janela_segundos - (agora - fila[0])) + 1
                return Veredito(
                    permitido=False,
                    tentativas_restantes=0,
                    segundos_para_liberar=max(espera, 1),
                )

            fila.append(agora)

            return Veredito(
                permitido=True,
                tentativas_restantes=self.maximo - len(fila),
            )

    def esquecer(self, identificador: str) -> None:
        """Zera a contagem de um identificador. Usado pelos testes."""
        with self._cadeado:
            self._registros.pop(identificador, None)

    def limpar_tudo(self) -> None:
        with self._cadeado:
            self._registros.clear()

    def podar(self, agora: Optional[float] = None) -> int:
        """
        Remove identificadores que nao aparecem ha mais de uma janela.

        Sem isso o dicionario cresceria para sempre, guardando um IP de cada
        visitante que ja passou pelo site. Devolve quantos foram removidos.
        """
        agora = time.monotonic() if agora is None else agora

        with self._cadeado:
            vazios = []

            for identificador, fila in self._registros.items():
                self._limpar_antigos(fila, agora)
                if not fila:
                    vazios.append(identificador)

            for identificador in vazios:
                del self._registros[identificador]

            return len(vazios)

    @property
    def quantidade_monitorada(self) -> int:
        with self._cadeado:
            return len(self._registros)


def identificar_cliente(request) -> str:
    """
    Descobre quem esta pedindo.

    Em producao tudo passa pelo Nginx, entao `request.client.host` seria sempre
    o IP do proprio Nginx e o limite valeria para o site inteiro em vez de por
    visitante. O Nginx ja envia o IP real no cabecalho `X-Real-IP` (ver
    nginx.conf), e e ele que usamos quando existe.

    Nota de seguranca: confiar num cabecalho so e correto porque o Nginx e a
    unica porta de entrada e ele sobrescreve esse valor. Se a API algum dia for
    exposta direto, este cabecalho passa a ser falsificavel.
    """
    cabecalhos = getattr(request, "headers", {}) or {}

    ip_real = cabecalhos.get("x-real-ip") or cabecalhos.get("X-Real-IP")
    if ip_real:
        return ip_real.strip()

    encaminhado = cabecalhos.get("x-forwarded-for") or cabecalhos.get("X-Forwarded-For")
    if encaminhado:
        # O primeiro da lista e o cliente original.
        return encaminhado.split(",")[0].strip()

    cliente = getattr(request, "client", None)
    if cliente is not None and getattr(cliente, "host", None):
        return cliente.host

    return "desconhecido"
