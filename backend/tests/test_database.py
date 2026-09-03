"""
Testes de database.py.

Nenhum teste aqui conecta num MongoDB de verdade: `connect=False` faz o PyMongo
so abrir conexao na primeira operacao, e nenhuma operacao acontece nestes testes.
E exatamente essa propriedade que torna o cliente seguro para fork -- entao
testa-la sem rede nao e um atalho, e o proprio ponto.
"""

import importlib

import pytest

import database


@pytest.fixture
def banco_recarregado(monkeypatch):
    """
    Recarrega o modulo com uma URI falsa, limpando o estado entre testes.

    A URI e sintaticamente valida mas aponta para um host inexistente. Como
    nada e consultado, nenhuma conexao chega a ser tentada.
    """
    monkeypatch.setenv("MONGO_URI", "mongodb://host-que-nao-existe.invalido:27017/")
    monkeypatch.setenv("MONGO_DB_NAME", "banco_de_teste")
    # Sem isto, cada ping esperaria os 5s de producao e a suite passaria de 10s.
    monkeypatch.setenv("MONGO_TIMEOUT_MS", "80")

    import core.config
    importlib.reload(core.config)

    modulo = importlib.reload(database)
    yield modulo

    # Deixa o modulo no estado original para nao contaminar os outros arquivos.
    importlib.reload(core.config)
    importlib.reload(database)


def test_sem_mongo_uri_tudo_fica_desligado_sem_estourar(monkeypatch):
    """
    O caso do desenvolvedor sem banco: precisa funcionar, so que sem historico
    e sem cache. Nenhuma excecao pode escapar daqui.
    """
    monkeypatch.delenv("MONGO_URI", raising=False)

    import core.config
    importlib.reload(core.config)
    modulo = importlib.reload(database)

    assert modulo.obter_banco() is None
    assert modulo.obter_colecao_analises() is None
    assert modulo.obter_colecao_cache_ia() is None
    assert modulo.banco_esta_respondendo() == (False, "nao configurado")

    importlib.reload(core.config)
    importlib.reload(database)


def test_o_cliente_e_criado_sem_conectar(banco_recarregado):
    """
    A versao anterior chamava server_info() no import, o que abria conexao na
    hora de ligar o sistema. Se o Atlas piscasse naquele segundo, o banco ficava
    desligado ate alguem reiniciar o container.

    Agora o cliente nasce com connect=False: nenhuma ida a rede acontece aqui.
    Se ainda houvesse, este teste travaria ate estourar o timeout.
    """
    db = banco_recarregado.obter_banco()

    assert db is not None
    assert db.name == "banco_de_teste"


def test_chamar_varias_vezes_reaproveita_o_mesmo_cliente(banco_recarregado):
    """
    obter_banco() e chamado a cada analise. Criar um cliente novo toda vez
    vazaria conexoes.
    """
    banco_recarregado.obter_banco()
    primeiro = banco_recarregado._cliente

    banco_recarregado.obter_banco()
    banco_recarregado.obter_banco()

    assert banco_recarregado._cliente is primeiro


def test_processo_filho_de_um_fork_ganha_conexao_propria(banco_recarregado, monkeypatch):
    """
    ESTE E O TESTE MAIS IMPORTANTE DO ARQUIVO.

    O worker do Celery roda com pool "prefork": ele duplica o proprio processo
    para trabalhar em paralelo. A documentacao do PyMongo diz explicitamente
    que um MongoClient nao pode ser compartilhado atraves de um fork -- o
    sintoma e travamento intermitente, sem erro e sem rastro no log.

    A protecao e amarrar o cliente ao PID de quem o criou. Aqui simulamos o
    fork trocando o PID que o modulo enxerga, e verificamos que ele percebe e
    cria um cliente novo em vez de herdar o antigo.
    """
    banco_recarregado.obter_banco()
    cliente_do_pai = banco_recarregado._cliente
    pid_do_pai = banco_recarregado._pid_do_cliente

    assert cliente_do_pai is not None

    # A partir daqui, o modulo acredita estar noutro processo.
    monkeypatch.setattr(banco_recarregado.os, "getpid", lambda: pid_do_pai + 1)

    banco_recarregado.obter_banco()

    assert banco_recarregado._cliente is not cliente_do_pai, (
        "O processo filho herdou o cliente do pai. E exatamente isso que a "
        "documentacao do PyMongo proibe e que causa travamento intermitente."
    )
    assert banco_recarregado._pid_do_cliente == pid_do_pai + 1


def test_ping_falho_nao_levanta_excecao(banco_recarregado):
    """
    /health chama isto. Um banco fora do ar precisa virar um relatorio, nunca
    um erro 500 no endpoint que existe justamente para dizer o que caiu.
    """
    ok, detalhe = banco_recarregado.banco_esta_respondendo()

    assert ok is False
    assert isinstance(detalhe, str) and detalhe.strip() != ""


def test_o_detalhe_do_ping_nao_vaza_a_string_de_conexao(banco_recarregado):
    """
    O detalhe vai para o /health, que e publico. Nao pode conter endereco,
    usuario nem senha do banco.
    """
    _, detalhe = banco_recarregado.banco_esta_respondendo()

    assert "mongodb://" not in detalhe
    assert "host-que-nao-existe" not in detalhe
    assert "27017" not in detalhe


def test_a_expiracao_do_cache_esta_num_prazo_razoavel():
    """
    Sem expiracao, toda pergunta ja feita ao chat ficaria guardada para sempre.
    Curto demais desperdicaria o cache; longo demais nao resolve o crescimento.
    """
    assert 7 <= database.DIAS_DE_CACHE <= 90
