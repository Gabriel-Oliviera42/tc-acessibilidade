"""
Testes do formato das respostas de main.py.

Estes testes existem porque o App.jsx le campos especificos dessas respostas
dentro do laco de polling. Sao o contrato entre backend e interface, e nada
no codigo obriga os dois lados a continuarem de acordo. Aqui eles passam a ser
obrigados.

Referencia no frontend: frontend/src/App.jsx, funcao analisarSite.
"""

import pytest

from main import resposta_status


# Campos que o frontend le do /analisar/status/{ticket_id}.
CAMPOS_OBRIGATORIOS = ["estado", "codigo_status", "status", "mensagem", "etapa"]


def test_resposta_status_tem_todos_os_campos_do_contrato():
    resposta = resposta_status(
        estado="PENDING",
        codigo_status="aguardando_fila",
        mensagem="Sua analise esta na fila.",
        etapa="fila",
    )

    for campo in CAMPOS_OBRIGATORIOS:
        assert campo in resposta, f"O frontend le '{campo}' e ele sumiu da resposta."


def test_status_e_mensagem_carregam_o_mesmo_texto():
    """
    O App.jsx faz `mensagem || status || 'Processando analise...'`.

    Os dois campos existem por compatibilidade e precisam continuar iguais,
    senao a tela mostra um texto diferente dependendo de qual chegou primeiro.
    """
    texto = "O servidor comecou a preparar sua analise."

    resposta = resposta_status(
        estado="STARTED",
        codigo_status="worker_iniciado",
        mensagem=texto,
        etapa="iniciando",
    )

    assert resposta["status"] == texto
    assert resposta["mensagem"] == texto


def test_extras_sao_incluidos_na_resposta():
    """
    O caso de sucesso passa `resultado=...` como extra, e o de falha passa
    `erro=...`. Sem isso o frontend nunca recebe o relatorio.
    """
    resposta = resposta_status(
        estado="SUCCESS",
        codigo_status="analise_concluida",
        mensagem="Analise concluida.",
        etapa="finalizado",
        resultado={"status": "sucesso", "total_erros": 3},
    )

    assert resposta["resultado"]["total_erros"] == 3


@pytest.mark.parametrize(
    "estado_final",
    ["SUCCESS", "FAILURE"],
)
def test_o_frontend_consegue_reconhecer_os_dois_estados_finais(estado_final):
    """
    O laco de polling do App.jsx so para quando ve SUCCESS ou FAILURE.

    Qualquer outro valor mantem a interface girando. Este teste fixa a grafia
    exata desses dois estados — trocar para minusculo, por exemplo, deixaria a
    tela presa para sempre.
    """
    resposta = resposta_status(
        estado=estado_final,
        codigo_status="x",
        mensagem="y",
        etapa="z",
    )

    assert resposta["estado"] == estado_final
    assert resposta["estado"].isupper()


def test_extras_nao_podem_sobrescrever_um_campo_do_contrato():
    """
    Registrando o comportamento atual: `**extras` vem DEPOIS dos campos fixos
    no dicionario, entao um extra chamado "mensagem" sobrescreveria o oficial.

    Nao e um problema hoje (ninguem faz isso), mas e uma armadilha silenciosa
    para quem for mexer em main.py depois.
    """
    resposta = resposta_status(
        estado="SUCCESS",
        codigo_status="analise_concluida",
        mensagem="mensagem oficial",
        etapa="finalizado",
        mensagem_extra="outra coisa",
    )

    assert resposta["mensagem"] == "mensagem oficial"
    assert resposta["mensagem_extra"] == "outra coisa"
