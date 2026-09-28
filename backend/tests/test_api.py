"""
Testes das rotas HTTP de main.py.

Diferente dos outros arquivos, aqui a aplicacao e exercitada de verdade pelo
cliente de teste do FastAPI: a requisicao passa por validacao de corpo,
limitador de uso e serializacao da resposta, exatamente como aconteceria com um
navegador de verdade.

O que NAO acontece: nada e enfileirado no Redis nem enviado ao Gemini. O envio
para a fila e substituido por um dublê, e a chave da IA fica vazia por conta da
fixture `ambiente_limpo` do conftest.
"""

import threading
import time

import pytest
from fastapi.testclient import TestClient

import main
from core.config import settings


@pytest.fixture
def cliente(monkeypatch):
    """
    Aplicacao pronta para teste, com a fila substituida e os limitadores zerados.

    Zerar os limitadores entre testes e essencial: sem isso, o primeiro teste
    que estourasse o limite faria todos os seguintes falharem por tabela.
    """
    # O dublê intercepta `apply_async`, e nao `delay`.
    #
    # Trocar a rota de `delay` para `apply_async` -- para poder escolher o
    # ticket antes de a analise comecar -- fez este dublê deixar de pegar a
    # chamada. Os testes passaram a rodar ANALISES DE VERDADE, abrindo Chromium
    # de verdade, e a suite travou. Foi assim que o descuido apareceu.
    def enfileirar_falso(*_args, **_kwargs):
        return None

    monkeypatch.setattr(main.tarefa_analisar_site, "apply_async", enfileirar_falso)

    main.limitador_analises.limpar_tudo()
    main.limitador_chat.limpar_tudo()

    with TestClient(main.app) as c:
        yield c

    main.limitador_analises.limpar_tudo()
    main.limitador_chat.limpar_tudo()


def analisar(cliente, url="https://example.com", ip="203.0.113.10"):
    return cliente.post("/analisar", json={"url": url}, headers={"x-real-ip": ip})


# ---------------------------------------------------------------------------
# Caminho feliz
# ---------------------------------------------------------------------------

def test_home_responde(cliente):
    resposta = cliente.get("/")

    assert resposta.status_code == 200


def test_analisar_devolve_ticket(cliente):
    resposta = analisar(cliente)

    assert resposta.status_code == 200

    corpo = resposta.json()

    # O ticket e gerado pela propria API (um UUID), e nao mais devolvido pelo
    # Celery: e conhecendo-o de antemao que da para responder na hora e deixar
    # a analise correr atras.
    import uuid

    assert corpo["estado"] == "RECEIVED"
    assert uuid.UUID(corpo["ticket_id"])  # levanta se nao for um UUID valido
    assert corpo["mensagem"].strip() != ""


# ---------------------------------------------------------------------------
# Limite de tamanho da entrada (Etapa 1.3)
# ---------------------------------------------------------------------------

def test_url_gigante_e_recusada_antes_de_entrar_na_fila(cliente):
    """
    Sem limite, um corpo de vários MB seria aceito, enfileirado e carregado na
    memória do worker.
    """
    url_gigante = "https://exemplo.com/" + ("a" * (settings.max_caracteres_url + 10))

    resposta = analisar(cliente, url=url_gigante)

    assert resposta.status_code == 422


def test_mensagem_gigante_no_chat_e_recusada_antes_de_ir_ao_gemini(cliente):
    """
    Esta e a protecao da cota pessoal da chave do Gemini: texto enorme nao
    chega nem a ser enviado.
    """
    texto = "a" * (settings.max_caracteres_mensagem_chat + 1)

    resposta = cliente.post("/chat", json={"mensagem": texto})

    assert resposta.status_code == 422


def test_mensagem_vazia_no_chat_e_recusada(cliente):
    resposta = cliente.post("/chat", json={"mensagem": ""})

    assert resposta.status_code == 422


def test_url_no_tamanho_limite_ainda_passa(cliente):
    """
    Confere que o limite nao esta apertado demais: exatamente no maximo, passa.
    """
    base = "https://exemplo.com/"
    url = base + "a" * (settings.max_caracteres_url - len(base))

    assert len(url) == settings.max_caracteres_url
    assert analisar(cliente, url=url).status_code == 200


# ---------------------------------------------------------------------------
# Limite de uso (Etapa 1.2)
# ---------------------------------------------------------------------------

def test_analises_sao_bloqueadas_ao_passar_do_limite(cliente):
    for i in range(settings.rate_limit_analises):
        assert analisar(cliente).status_code == 200, f"pedido {i + 1} deveria passar"

    resposta = analisar(cliente)

    assert resposta.status_code == 429


def test_resposta_de_limite_traz_mensagem_amigavel_e_retry_after(cliente):
    for _ in range(settings.rate_limit_analises):
        analisar(cliente)

    resposta = analisar(cliente)
    corpo = resposta.json()

    assert resposta.status_code == 429
    assert "Retry-After" in resposta.headers
    assert int(resposta.headers["Retry-After"]) > 0

    assert corpo["codigo_status"] == "limite_de_uso"

    mensagem = corpo["mensagem"].lower()
    assert mensagem.strip() != ""
    for jargao in ["rate limit", "429", "throttle", "quota", "exception"]:
        assert jargao not in mensagem, f"a mensagem vaza o jargao '{jargao}'"


def test_o_limite_e_por_visitante_e_nao_global(cliente):
    """
    O erro mais grave possivel neste recurso seria um visitante abusado
    derrubar o site para todos os outros.
    """
    for _ in range(settings.rate_limit_analises):
        analisar(cliente, ip="203.0.113.10")

    assert analisar(cliente, ip="203.0.113.10").status_code == 429
    assert analisar(cliente, ip="198.51.100.20").status_code == 200


def test_limite_do_chat_e_separado_do_limite_de_analises(cliente):
    """
    Gastar as analises nao pode bloquear o chat: sao custos diferentes.
    """
    for _ in range(settings.rate_limit_analises):
        analisar(cliente)

    assert analisar(cliente).status_code == 429

    resposta = cliente.post(
        "/chat",
        json={"mensagem": "como corrijo um alt de imagem?"},
        headers={"x-real-ip": "203.0.113.10"},
    )

    assert resposta.status_code == 200


def test_pedido_bloqueado_nao_entra_na_fila(cliente, monkeypatch):
    """
    O limite precisa agir ANTES de enfileirar. Se enfileirasse e so depois
    recusasse, o servidor ainda pagaria o custo da analise.
    """
    enfileirados = []

    class TarefaFalsa:
        id = "x"

    monkeypatch.setattr(
        main.tarefa_analisar_site,
        "apply_async",
        lambda args=None, **_kwargs: (enfileirados.append((args or [None])[0]), TarefaFalsa())[1],
    )

    for _ in range(settings.rate_limit_analises):
        analisar(cliente)

    quantidade_antes = len(enfileirados)

    analisar(cliente)

    assert len(enfileirados) == quantidade_antes, (
        "Um pedido bloqueado pelo limite ainda foi enfileirado."
    )


# ---------------------------------------------------------------------------
# Chat sem chave configurada
# ---------------------------------------------------------------------------

def test_chat_sem_chave_responde_erro_amigavel_e_nao_500(cliente):
    """
    Um dos casos ruins de uso listados no AGENTS.md: IA sem chave configurada.
    A resposta precisa ser 200 com aviso, e nao erro do servidor.
    """
    resposta = cliente.post(
        "/chat",
        json={"mensagem": "oi"},
        headers={"x-real-ip": "203.0.113.99"},
    )

    assert resposta.status_code == 200

    dados = resposta.json()["resposta"]
    assert dados["status"] == "erro"
    assert dados["mensagem"].strip() != ""


# ---------------------------------------------------------------------------
# Contrato do status, visto pela rota de verdade
# ---------------------------------------------------------------------------

class _EstadoFalso:
    """Dublê de AsyncResult, para testar a rota sem precisar de um Redis vivo."""

    def __init__(self, estado, info=None):
        self._estado = estado
        self.info = info

    @property
    def state(self):
        if isinstance(self._estado, Exception):
            raise self._estado
        return self._estado

    @property
    def result(self):
        return self.info


def _fixar_estado(monkeypatch, estado, info=None):
    monkeypatch.setattr(
        main,
        "AsyncResult",
        lambda ticket_id, app=None: _EstadoFalso(estado, info),
    )


def test_status_de_ticket_desconhecido_responde_aguardando_fila(cliente, monkeypatch):
    """
    Um ticket que nunca existiu aparece como PENDING no Celery. A rota precisa
    responder normalmente, com o contrato completo, em vez de estourar.
    """
    _fixar_estado(monkeypatch, "PENDING")

    resposta = cliente.get("/analisar/status/ticket-que-nao-existe")

    assert resposta.status_code == 200

    corpo = resposta.json()
    for campo in ["estado", "codigo_status", "status", "mensagem", "etapa"]:
        assert campo in corpo

    assert corpo["estado"] == "PENDING"
    assert corpo["codigo_status"] == "aguardando_fila"


def test_status_devolve_o_resultado_quando_a_analise_termina(cliente, monkeypatch):
    _fixar_estado(monkeypatch, "SUCCESS", {"status": "sucesso", "total_erros": 7})

    corpo = cliente.get("/analisar/status/abc").json()

    assert corpo["estado"] == "SUCCESS"
    assert corpo["resultado"]["total_erros"] == 7


def test_status_repassa_a_etapa_do_progresso(cliente, monkeypatch):
    _fixar_estado(
        monkeypatch,
        "PROGRESS",
        {
            "etapa": "executando_axe",
            "codigo_status": "executando_axe",
            "mensagem": "Verificando acessibilidade.",
        },
    )

    corpo = cliente.get("/analisar/status/abc").json()

    assert corpo["etapa"] == "executando_axe"
    assert corpo["mensagem"] == "Verificando acessibilidade."


# ---------------------------------------------------------------------------
# Fila fora do ar (Etapa 2.2, antecipada porque os testes acima a exigiram)
# ---------------------------------------------------------------------------

def test_status_com_redis_fora_do_ar_responde_503_amigavel(cliente, monkeypatch):
    """
    Antes desta correcao, o Redis indisponivel fazia a rota estourar com HTTP
    500 -- e o frontend, que pergunta de 2 em 2 segundos, tomava 500 a cada
    volta e mostrava "Erro ao conectar com o servidor Python".
    """
    _fixar_estado(monkeypatch, ConnectionError("Error 111 connecting to redis:6379"))

    resposta = cliente.get("/analisar/status/abc")

    assert resposta.status_code == 503

    corpo = resposta.json()
    assert corpo["codigo_status"] == "fila_indisponivel"
    assert corpo["mensagem"] == corpo["status"]

    mensagem = corpo["mensagem"].lower()
    for jargao in ["redis", "connection", "6379", "traceback", "celery"]:
        assert jargao not in mensagem, f"a mensagem vaza o jargao '{jargao}'"


def test_modo_sem_fila_responde_na_hora(cliente, monkeypatch):
    """
    No modo sem fila, o POST nao pode esperar a analise terminar.

    Sem Redis, `apply_async` nao enfileira: ele EXECUTA a analise ali mesmo. Se
    for chamado direto no handler, o POST fica preso os 4 a 10 segundos da
    analise inteira, e a tela passa esse tempo mostrando uma frase parada --
    foi exatamente a reclamacao que originou esta mudanca.

    Aqui a tarefa demora meio segundo de proposito. Se o POST voltar antes
    disso, e porque ela esta correndo atras, como deve.
    """
    import dataclasses

    comecou = threading.Event()
    terminou = threading.Event()

    def tarefa_lenta(*_args, **_kwargs):
        comecou.set()
        time.sleep(0.5)
        terminou.set()

    # `settings` e um dataclass congelado: nao da para trocar um campo dele.
    # Trocamos o objeto inteiro por uma copia com o modo sem fila ligado.
    monkeypatch.setattr(
        main, "settings", dataclasses.replace(main.settings, executar_sem_fila=True)
    )
    monkeypatch.setattr(main.tarefa_analisar_site, "apply_async", tarefa_lenta)

    inicio = time.monotonic()
    resposta = analisar(cliente, ip="198.51.100.91")
    demorou = time.monotonic() - inicio

    assert resposta.status_code == 200
    assert demorou < 0.3, (
        f"o POST segurou a resposta por {demorou:.2f}s -- ele deveria devolver o "
        "ticket na hora e deixar a analise correr atras"
    )

    # E a analise realmente comecou, em vez de ter sido esquecida.
    assert comecou.wait(timeout=5), "a analise nem chegou a comecar"
    assert terminou.wait(timeout=5), "a analise comecou mas nao terminou"


def test_analisar_com_fila_fora_do_ar_responde_503_amigavel(cliente, monkeypatch):
    def explodir(*_args, **_kwargs):
        raise ConnectionError("Error 111 connecting to redis:6379")

    monkeypatch.setattr(main.tarefa_analisar_site, "apply_async", explodir)

    resposta = analisar(cliente, ip="198.51.100.77")

    assert resposta.status_code == 503
    assert resposta.json()["codigo_status"] == "fila_indisponivel"


# ---------------------------------------------------------------------------
# /health (Etapa 2.5)
# ---------------------------------------------------------------------------
#
# As checagens do /health conversam com Redis, Mongo e worker. Deixar isso
# acontecer de verdade nos testes somava ~40 segundos de espera por timeout e
# tornava o resultado dependente da rede do momento. Aqui as tres dependencias
# sao simuladas, o que ainda permite testar o que importa: o formato da
# resposta, o que ela nunca pode vazar, e os dois cenarios (tudo no ar e tudo
# fora do ar), inclusive o "tudo no ar", que sem simulacao seria impossivel.


class _ConexaoFalsa:
    def __init__(self, funciona):
        self._funciona = funciona

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def ensure_connection(self, **_):
        if not self._funciona:
            raise ConnectionError("Error 111 connecting to redis:6379")


def _simular_infra(monkeypatch, *, fila_ok, banco_ok, trabalhadores):
    monkeypatch.setattr(
        main.celery_app, "connection_for_read", lambda: _ConexaoFalsa(fila_ok)
    )
    monkeypatch.setattr(
        main.celery_app.control,
        "ping",
        lambda timeout=None: [{"worker": "pong"}] * trabalhadores,
    )
    monkeypatch.setattr(
        main,
        "banco_esta_respondendo",
        lambda: (banco_ok, "respondendo em 12ms" if banco_ok else "ServerSelectionTimeoutError"),
    )


def test_health_com_tudo_no_ar_diz_que_pode_analisar(cliente, monkeypatch):
    _simular_infra(monkeypatch, fila_ok=True, banco_ok=True, trabalhadores=2)

    corpo = cliente.get("/health").json()

    assert corpo["status"] == "ok"
    assert corpo["pode_analisar"] is True
    assert corpo["componentes"]["trabalhadores"]["detalhe"] == "2 ativo(s)"


def test_health_responde_mesmo_com_tudo_fora_do_ar(cliente, monkeypatch):
    """
    O endpoint existe justamente para dizer o que caiu. Se ele proprio caisse
    junto, nao serviria para nada.
    """
    _simular_infra(monkeypatch, fila_ok=False, banco_ok=False, trabalhadores=0)

    resposta = cliente.get("/health")

    assert resposta.status_code == 200

    corpo = resposta.json()
    assert corpo["status"] == "degradado"
    assert corpo["pode_analisar"] is False

    for componente in ["fila", "banco", "ia", "trabalhadores"]:
        assert componente in corpo["componentes"], f"falta o componente '{componente}'"
        assert "ok" in corpo["componentes"][componente]
        assert "detalhe" in corpo["componentes"][componente]


def test_health_banco_caido_nao_impede_analisar(cliente, monkeypatch):
    """
    Banco caido tira historico e cache, mas a analise de acessibilidade -- o
    nucleo do produto -- continua funcionando. Confundir os dois faria alguem
    reiniciar o servidor a toa.
    """
    _simular_infra(monkeypatch, fila_ok=True, banco_ok=False, trabalhadores=1)

    corpo = cliente.get("/health").json()

    assert corpo["pode_analisar"] is True
    assert corpo["componentes"]["banco"]["ok"] is False


def test_health_sem_trabalhador_avisa_que_nao_da_para_analisar(cliente, monkeypatch):
    """
    Fila no ar mas nenhum worker vivo e exatamente o cenario em que o usuario
    via a tela girar para sempre. O /health precisa denunciar isso.
    """
    _simular_infra(monkeypatch, fila_ok=True, banco_ok=True, trabalhadores=0)

    corpo = cliente.get("/health").json()

    assert corpo["pode_analisar"] is False
    assert corpo["componentes"]["trabalhadores"]["ok"] is False


def test_health_nao_vaza_endereco_nem_credencial(cliente, monkeypatch):
    """
    /health fica acessivel publicamente atraves do Nginx. O corpo nao pode
    conter string de conexao, IP interno, usuario ou chave.
    """
    _simular_infra(monkeypatch, fila_ok=False, banco_ok=False, trabalhadores=0)

    texto = cliente.get("/health").text.lower()

    for segredo in ["mongodb://", "mongodb+srv", "redis://", "password", "senha",
                    "@cluster", "6379", "27017", "aiza"]:
        assert segredo not in texto, f"/health esta vazando '{segredo}'"


def test_health_marca_banco_e_ia_como_nao_essenciais(cliente, monkeypatch):
    _simular_infra(monkeypatch, fila_ok=True, banco_ok=True, trabalhadores=1)

    componentes = cliente.get("/health").json()["componentes"]

    assert componentes["banco"]["essencial"] is False
    assert componentes["ia"]["essencial"] is False
