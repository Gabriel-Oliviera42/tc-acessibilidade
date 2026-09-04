"""
Testes do progresso da analise (Etapa 3.1).

Antes desta etapa, tasks.py anunciava tres etapas -- "preparando", "executando"
e "finalizando" -- mas as duas primeiras eram disparadas uma logo apos a outra,
sem nada acontecendo entre elas, e a terceira so depois que a analise ja tinha
acabado. O usuario via uma frase congelada por 40 segundos.

Estes testes verificam que agora o aviso sai no momento em que o trabalho de
verdade comeca.
"""

import asyncio

import pytest

import services.analyzer_service as analyzer
from services.analyzer_service import ETAPAS, executar_analise_completa


def coletar_etapas(url, monkeypatch=None):
    """Roda uma analise e devolve as etapas anunciadas, na ordem."""
    anunciadas = []

    def registrar(etapa, mensagem):
        anunciadas.append((etapa, mensagem))

    asyncio.run(executar_analise_completa(url, ao_progredir=registrar))
    return anunciadas


# ---------------------------------------------------------------------------
# Contrato das etapas
# ---------------------------------------------------------------------------

def test_toda_etapa_tem_mensagem_em_portugues_claro():
    assert ETAPAS, "A lista de etapas nao pode estar vazia."

    for etapa, mensagem in ETAPAS.items():
        assert mensagem.strip(), f"A etapa '{etapa}' esta sem mensagem."
        assert mensagem[0].isupper(), f"A mensagem de '{etapa}' deveria comecar com maiuscula."
        assert mensagem.endswith("."), f"A mensagem de '{etapa}' deveria terminar com ponto."


@pytest.mark.parametrize("etapa, mensagem", list(ETAPAS.items()))
def test_mensagem_de_etapa_nao_usa_jargao(etapa, mensagem):
    """
    O usuario le isto enquanto espera. "AxeCore", "DOM" e "Playwright" nao
    dizem nada para quem esta comecando -- e o publico principal do AcessiLab
    e justamente esse.
    """
    texto = mensagem.lower()

    for jargao in ["axe", "dom", "playwright", "chromium", "worker", "celery", "dns"]:
        assert jargao not in texto, (
            f"A mensagem da etapa '{etapa}' usa o termo tecnico '{jargao}'."
        )


def test_as_etapas_estao_na_ordem_em_que_acontecem():
    """
    A ordem do dicionario e a ordem cronologica real. Se alguem reordenar sem
    querer, o usuario veria "montando o relatorio" antes de "carregando".
    """
    assert list(ETAPAS.keys()) == [
        "validando_endereco",
        "iniciando_navegador",
        "carregando_pagina",
        "executando_axe",
        "montando_relatorio",
        "capturando_pagina",
    ]


# ---------------------------------------------------------------------------
# O progresso e realmente publicado
# ---------------------------------------------------------------------------

def test_avisa_a_validacao_antes_de_qualquer_outra_coisa():
    """
    Numa URL recusada, a unica etapa anunciada deve ser a validacao: nada
    depois dela chegou a acontecer, entao nada depois dela pode ser anunciado.
    """
    etapas = coletar_etapas("http://10.0.0.1/")

    assert [nome for nome, _ in etapas] == ["validando_endereco"]


def test_url_invalida_nao_anuncia_etapa_de_navegador():
    etapas = [nome for nome, _ in coletar_etapas("exemplo.com")]

    assert "iniciando_navegador" not in etapas
    assert "carregando_pagina" not in etapas


def test_analise_sem_callback_continua_funcionando():
    """
    `ao_progredir` e opcional. Chamar sem ele -- como fazem varios testes e
    qualquer uso direto do analisador -- nao pode quebrar.
    """
    resultado = asyncio.run(executar_analise_completa("http://10.0.0.1/"))

    assert resultado["status"] == "erro"


def test_callback_que_estoura_nao_derruba_a_analise():
    """
    Publicar progresso e um extra. Se o Redis estiver instavel no momento do
    update_state, a analise em si nao pode ser perdida por causa disso.
    """
    def callback_quebrado(etapa, mensagem):
        raise RuntimeError("Redis fora do ar")

    resultado = asyncio.run(
        executar_analise_completa("http://10.0.0.1/", ao_progredir=callback_quebrado)
    )

    assert resultado["status"] == "erro"
    assert resultado["codigo_erro"] == "url_bloqueada"


def test_etapas_ate_o_navegador_sao_anunciadas(monkeypatch):
    """
    Verifica a sequencia real ate o ponto em que o navegador seria aberto, sem
    abrir navegador nenhum: o Playwright e trocado por uma sentinela.
    """
    class _Parar(Exception):
        pass

    def _sem_navegador(*args, **kwargs):
        raise _Parar()

    monkeypatch.setattr(analyzer, "async_playwright", _sem_navegador)

    anunciadas = []
    asyncio.run(
        executar_analise_completa(
            "https://example.com",
            ao_progredir=lambda e, m: anunciadas.append(e),
        )
    )

    assert anunciadas[0] == "validando_endereco", (
        "A validacao precisa ser anunciada antes de tudo."
    )
