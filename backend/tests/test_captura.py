"""
Testes do arquivo da captura de tela.

POR QUE ESTE ARQUIVO EXISTE
---------------------------
O nome do arquivo da foto e montado a partir do ticket, e o ticket chega pela
URL -- ou seja, vem de fora. Um ticket como `../../.env` faria o servidor
entregar um arquivo que nao e dele.

A protecao existe (`caminho_da_captura` higieniza o texto) e funciona: testada
a mao contra travessia de pasta, todas as tentativas respondem 404 ou 400. So
que nao havia teste nenhum cobrindo isso. Protecao sem teste e protecao que
alguem apaga numa refatoracao sem ninguem ver -- e esta e a unica rota do
sistema que le do disco a partir de texto do usuario.
"""

import pytest

from services.captura_service import PASTA_CAPTURAS, caminho_da_captura


# Cada um destes tenta sair da pasta de capturas de um jeito diferente.
ENTRADAS_MALICIOSAS = [
    "../../../../etc/passwd",
    "../.env",
    "..\\..\\windows\\system32\\config\\sam",
    "abc/../../../.env",
    "....//....//.env",
    "/etc/shadow",
    "C:\\Windows\\win.ini",
    "arquivo.png\x00.txt",
    "%2e%2e%2f%2e%2e%2f",
]


@pytest.mark.parametrize("entrada", ENTRADAS_MALICIOSAS)
def test_ticket_malicioso_nunca_escapa_da_pasta(entrada):
    """
    O caminho resultante tem de continuar DENTRO da pasta de capturas,
    aconteca o que acontecer com o texto de entrada.
    """
    try:
        caminho = caminho_da_captura(entrada)
    except ValueError:
        # Recusar tambem e uma resposta correta.
        return

    pasta = PASTA_CAPTURAS.resolve()
    assert caminho.resolve().parent == pasta, (
        f"o ticket {entrada!r} gerou {caminho}, fora de {pasta}"
    )
    assert caminho.suffix == ".png", "o arquivo tem de ser sempre .png"


@pytest.mark.parametrize("entrada", ["", "   ", "///", "..", "@#$%^&*()"])
def test_ticket_sem_nada_aproveitavel_e_recusado(entrada):
    """
    Sobrando nada depois da limpeza, o certo e recusar -- e nao devolver o
    caminho da propria pasta, ou um arquivo com nome vazio.
    """
    with pytest.raises(ValueError):
        caminho_da_captura(entrada)


def test_ticket_normal_vira_o_arquivo_esperado():
    ticket = "1b4e28ba-2fa1-11d2-883f-0016d3cca427"

    caminho = caminho_da_captura(ticket)

    assert caminho.name == f"{ticket}.png"
    assert caminho.parent.resolve() == PASTA_CAPTURAS.resolve()


def test_ticket_gigante_nao_vira_nome_de_arquivo_gigante():
    """
    Nome de arquivo tem limite no sistema operacional. Um ticket de 10 mil
    caracteres viraria um erro do sistema no meio da analise, e nao uma recusa
    limpa.
    """
    caminho = caminho_da_captura("a" * 10_000)

    assert len(caminho.name) <= 68, f"nome com {len(caminho.name)} caracteres"
    assert caminho.parent.resolve() == PASTA_CAPTURAS.resolve()
