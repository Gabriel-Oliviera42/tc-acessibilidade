"""
Acesso ao MongoDB Atlas.

Guarda duas coisas: o historico das analises e o cache das respostas da IA.
Nenhuma das duas e essencial -- se o banco estiver fora do ar, a analise de
acessibilidade continua funcionando normalmente. Esse principio orienta todo
este arquivo: aqui nada pode derrubar o resto do sistema.

O QUE MUDOU NA ETAPA 2 E POR QUE
--------------------------------
A versao anterior criava o MongoClient na hora do `import` e ja disparava um
`server_info()` para testar a conexao. Isso causava tres problemas reais:

1. Nao era seguro com o Celery. O worker roda com pool "prefork": ele duplica o
   proprio processo para trabalhar em paralelo. Como o cliente era criado antes
   dessa duplicacao, os processos filhos herdavam e dividiam a mesma conexao --
   coisa que a documentacao do PyMongo proibe explicitamente. O sintoma e o pior
   possivel: nao da erro, so trava de vez em quando, sem deixar rastro.

2. Se o Atlas piscasse no exato segundo da inicializacao, `db` virava None para
   sempre. Sem historico e sem cache ate alguem reiniciar o container -- sem
   aviso na tela e sem erro visivel.

3. O `server_info()` no import atrapalhava o PyMongo, que ja sabe conectar
   sozinho quando precisa e reconectar quando cai.

Agora: o cliente e criado sob demanda, com `connect=False`, e amarrado ao PID do
processo que o criou. Se o PID mudar -- ou seja, se estivermos num processo
filho nascido de um fork -- um cliente novo e criado para aquele processo.
"""

import os
import threading
from datetime import datetime
from typing import Optional

from pymongo import ASCENDING, MongoClient
from pymongo.errors import PyMongoError

from core.config import settings
from core.logging_config import get_logger


logger = get_logger("Banco de Dados")


def log_banco(mensagem: str) -> None:
    logger.info(mensagem)


# Estado por processo. O PID entra junto para detectar fork.
_cliente: Optional[MongoClient] = None
_pid_do_cliente: Optional[int] = None
_indices_criados = False
_cadeado = threading.Lock()

# Quantos dias uma resposta fica no cache da IA antes de ser apagada sozinha.
DIAS_DE_CACHE = 30


def _criar_cliente() -> Optional[MongoClient]:
    if not settings.mongo_uri:
        return None

    # connect=False: nao abre conexao agora. O PyMongo conecta na primeira
    # operacao de verdade. Isso e o que torna o cliente seguro para fork e o
    # que evita travar a inicializacao do backend esperando a nuvem responder.
    return MongoClient(
        settings.mongo_uri,
        connect=False,
        serverSelectionTimeoutMS=settings.mongo_timeout_ms,
        connectTimeoutMS=settings.mongo_timeout_ms,
        socketTimeoutMS=settings.mongo_timeout_ms * 2,
    )


def obter_banco():
    """
    Devolve o banco, ou None se o MongoDB nao estiver configurado.

    Nao levanta excecao e nao faz I/O: e barato chamar a cada uso.
    """
    global _cliente, _pid_do_cliente

    if not settings.mongo_uri:
        return None

    pid_atual = os.getpid()

    with _cadeado:
        # PID diferente significa que este processo nasceu de um fork depois do
        # cliente ter sido criado. Herdar aquele cliente e justamente o que a
        # documentacao do PyMongo proibe -- entao criamos um novo aqui.
        if _cliente is None or _pid_do_cliente != pid_atual:
            if _cliente is not None:
                log_banco(f"Processo {pid_atual} nasceu de um fork; criando conexao propria.")

            _cliente = _criar_cliente()
            _pid_do_cliente = pid_atual

        if _cliente is None:
            return None

        return _cliente[settings.mongo_db_name]


def _garantir_indices(db) -> None:
    """
    Cria os indices uma vez por processo, sem derrubar nada se falhar.

    Sao dois:

    - `mensagem` no cache da IA. Sem ele, cada consulta ao cache le a colecao
      inteira, e a colecao so cresce. Funciona bem com pouca coisa e vai
      ficando lento sem ninguem perceber.

    - expiracao automatica no mesmo cache. Sem ela, toda pergunta ja feita fica
      guardada para sempre.
    """
    global _indices_criados

    if _indices_criados or db is None:
        return

    try:
        db["cache_ia"].create_index([("mensagem", ASCENDING)], name="idx_mensagem")
        db["cache_ia"].create_index(
            [("data_hora", ASCENDING)],
            name="idx_expiracao",
            expireAfterSeconds=DIAS_DE_CACHE * 24 * 60 * 60,
        )
        _indices_criados = True
        log_banco(f"Indices do cache conferidos (expiracao em {DIAS_DE_CACHE} dias).")
    except PyMongoError as erro:
        # Falta de permissao para criar indice nao pode impedir o cache de
        # funcionar; so fica mais lento.
        logger.warning(f"Nao foi possivel criar os indices do cache: {erro}")
        _indices_criados = True


def obter_colecao_analises():
    """Colecao do historico. None quando o banco nao esta disponivel."""
    db = obter_banco()
    return None if db is None else db["historico_analises"]


def obter_colecao_cache_ia():
    """Colecao do cache da IA. None quando o banco nao esta disponivel."""
    db = obter_banco()

    if db is None:
        return None

    _garantir_indices(db)
    return db["cache_ia"]


def banco_esta_respondendo() -> tuple:
    """
    Faz um ping de verdade no banco. Usado pelo endpoint /health.

    Devolve (esta_ok, descricao). Nunca levanta excecao.
    """
    if not settings.mongo_uri:
        return False, "nao configurado"

    db = obter_banco()

    if db is None:
        return False, "nao configurado"

    try:
        inicio = datetime.now()
        db.command("ping")
        ms = (datetime.now() - inicio).total_seconds() * 1000
        return True, f"respondendo em {ms:.0f}ms"
    except Exception as erro:
        # A mensagem fica no log; para fora vai so o tipo do erro.
        logger.warning(f"Ping ao MongoDB falhou: {erro}")
        return False, type(erro).__name__


if settings.mongo_uri:
    log_banco("MongoDB configurado. A conexao sera aberta na primeira consulta.")
else:
    log_banco("MONGO_URI nao encontrada. Historico e cache ficam desativados.")
