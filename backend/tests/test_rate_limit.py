"""
Testes de core/rate_limit.py.

O tempo e injetado em todos os testes (parametro `agora`), entao nenhum teste
precisa dormir. A suite inteira continua rodando em segundos.
"""

import pytest

from core.rate_limit import LimitadorDeUso, identificar_cliente


def test_permite_ate_o_limite():
    limitador = LimitadorDeUso(maximo=3, janela_segundos=60)

    for i in range(3):
        veredito = limitador.verificar("1.2.3.4", agora=100.0)
        assert veredito.permitido is True, f"pedido {i + 1} deveria passar"


def test_recusa_o_pedido_seguinte_ao_limite():
    limitador = LimitadorDeUso(maximo=3, janela_segundos=60)

    for _ in range(3):
        limitador.verificar("1.2.3.4", agora=100.0)

    veredito = limitador.verificar("1.2.3.4", agora=100.0)

    assert veredito.permitido is False
    assert veredito.tentativas_restantes == 0
    assert veredito.segundos_para_liberar > 0


def test_conta_quantas_tentativas_ainda_restam():
    limitador = LimitadorDeUso(maximo=3, janela_segundos=60)

    assert limitador.verificar("ip", agora=1.0).tentativas_restantes == 2
    assert limitador.verificar("ip", agora=1.0).tentativas_restantes == 1
    assert limitador.verificar("ip", agora=1.0).tentativas_restantes == 0


def test_cada_visitante_tem_seu_proprio_limite():
    """
    O erro classico neste tipo de codigo e um contador global, que faria um
    visitante barrar todos os outros.
    """
    limitador = LimitadorDeUso(maximo=2, janela_segundos=60)

    limitador.verificar("visitante-a", agora=10.0)
    limitador.verificar("visitante-a", agora=10.0)

    assert limitador.verificar("visitante-a", agora=10.0).permitido is False
    assert limitador.verificar("visitante-b", agora=10.0).permitido is True


def test_a_janela_desliza_e_libera_de_novo():
    limitador = LimitadorDeUso(maximo=2, janela_segundos=60)

    limitador.verificar("ip", agora=0.0)
    limitador.verificar("ip", agora=0.0)
    assert limitador.verificar("ip", agora=30.0).permitido is False

    # Passados 61 segundos, os dois primeiros saem da janela.
    assert limitador.verificar("ip", agora=61.0).permitido is True


def test_a_janela_e_deslizante_e_nao_por_blocos_de_relogio():
    """
    Num limitador por blocos fixos, quem faz o limite no fim de um bloco e o
    limite de novo no inicio do proximo consegue o dobro de uma vez. Aqui isso
    nao acontece: a contagem sempre olha os ultimos N segundos.
    """
    limitador = LimitadorDeUso(maximo=2, janela_segundos=60)

    limitador.verificar("ip", agora=59.0)
    limitador.verificar("ip", agora=59.5)

    assert limitador.verificar("ip", agora=60.5).permitido is False
    assert limitador.verificar("ip", agora=118.0).permitido is False
    assert limitador.verificar("ip", agora=120.0).permitido is True


def test_insistir_nao_prolonga_o_bloqueio():
    """
    Tentativa recusada nao e registrada. Se fosse, quem apertasse F5 sem parar
    empurraria a janela para frente e nunca mais conseguiria entrar -- uma
    punicao que o usuario comum nao entenderia.
    """
    limitador = LimitadorDeUso(maximo=1, janela_segundos=60)

    limitador.verificar("ip", agora=0.0)

    for instante in [10.0, 20.0, 30.0, 40.0, 50.0]:
        assert limitador.verificar("ip", agora=instante).permitido is False

    assert limitador.verificar("ip", agora=61.0).permitido is True


def test_tempo_de_espera_informado_faz_sentido():
    limitador = LimitadorDeUso(maximo=1, janela_segundos=600)

    limitador.verificar("ip", agora=0.0)
    veredito = limitador.verificar("ip", agora=100.0)

    assert veredito.permitido is False
    # Faltam ~500s. Um segundo a mais e arredondamento para cima, de proposito.
    assert 500 <= veredito.segundos_para_liberar <= 502


# ---------------------------------------------------------------------------
# Memoria
# ---------------------------------------------------------------------------

def test_poda_remove_visitantes_antigos():
    """
    Sem poda, o dicionario guardaria um registro por IP que ja visitou o site,
    para sempre. Vazamento lento, do tipo que so aparece meses depois.
    """
    limitador = LimitadorDeUso(maximo=5, janela_segundos=60)

    for i in range(50):
        limitador.verificar(f"ip-{i}", agora=0.0)

    assert limitador.quantidade_monitorada == 50

    removidos = limitador.podar(agora=61.0)

    assert removidos == 50
    assert limitador.quantidade_monitorada == 0


def test_poda_preserva_quem_ainda_esta_dentro_da_janela():
    limitador = LimitadorDeUso(maximo=5, janela_segundos=60)

    limitador.verificar("antigo", agora=0.0)
    limitador.verificar("recente", agora=55.0)

    limitador.podar(agora=61.0)

    assert limitador.quantidade_monitorada == 1
    assert limitador.verificar("recente", agora=61.0).tentativas_restantes == 3


# ---------------------------------------------------------------------------
# Configuracao invalida
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("maximo, janela", [(0, 60), (-1, 60), (5, 0), (5, -10)])
def test_configuracao_invalida_falha_na_criacao(maximo, janela):
    """
    Melhor estourar ao ligar o sistema do que rodar com um limite sem sentido
    -- um maximo 0 recusaria todo mundo em silencio.
    """
    with pytest.raises(ValueError):
        LimitadorDeUso(maximo=maximo, janela_segundos=janela)


# ---------------------------------------------------------------------------
# Identificacao do visitante
# ---------------------------------------------------------------------------

class RequisicaoFalsa:
    class _Cliente:
        def __init__(self, host):
            self.host = host

    def __init__(self, headers=None, host=None):
        self.headers = headers or {}
        self.client = self._Cliente(host) if host else None


def test_usa_o_ip_real_enviado_pelo_nginx():
    """
    Sem isto, em producao todo mundo seria identificado como o IP do Nginx e o
    limite valeria para o site inteiro, e nao por visitante.
    """
    requisicao = RequisicaoFalsa(
        headers={"x-real-ip": "200.100.50.25"},
        host="172.18.0.5",
    )

    assert identificar_cliente(requisicao) == "200.100.50.25"


def test_aceita_x_forwarded_for_e_pega_o_primeiro():
    requisicao = RequisicaoFalsa(
        headers={"x-forwarded-for": "200.100.50.25, 10.0.0.1, 172.18.0.5"},
    )

    assert identificar_cliente(requisicao) == "200.100.50.25"


def test_cai_para_o_ip_da_conexao_quando_nao_ha_cabecalho():
    requisicao = RequisicaoFalsa(host="192.168.1.77")

    assert identificar_cliente(requisicao) == "192.168.1.77"


def test_nunca_estoura_quando_nao_da_para_identificar():
    """
    Identificar o cliente nao pode derrubar a requisicao. Na duvida, devolve um
    rotulo unico e segue.
    """
    assert identificar_cliente(RequisicaoFalsa()) == "desconhecido"
    assert identificar_cliente(RequisicaoFalsa(headers={})) == "desconhecido"


def test_ignora_espacos_em_volta_do_ip():
    requisicao = RequisicaoFalsa(headers={"x-real-ip": "  200.100.50.25  "})

    assert identificar_cliente(requisicao) == "200.100.50.25"
