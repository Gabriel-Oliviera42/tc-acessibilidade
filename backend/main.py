import asyncio
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

from celery.result import AsyncResult
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from core.config import settings
from core.logging_config import get_logger, setup_logging
from core.rate_limit import LimitadorDeUso, identificar_cliente
from core.url_guard import normalizar_endereco_local
from celery_app import celery_app
from database import banco_esta_respondendo
from services.captura_service import caminho_da_captura
from services.ai_service import gerar_resposta_chat
from services.ia_remota import repassar_pergunta
from tasks import tarefa_analisar_site


setup_logging()

logger = get_logger("API")

@asynccontextmanager
async def ciclo_de_vida(_app: FastAPI):
    """
    O que acontece ao ligar e ao desligar a API.

    No modo sem fila, quem roda a analise e esta propria API -- entao e ela que
    precisa pagar o custo do primeiro Chromium, no arranque, e nao na primeira
    analise de alguem. Em producao ha worker separado, e o aquecimento acontece
    la (ver celery_app.py); faze-lo aqui tambem so gastaria memoria num
    processo que nunca vai abrir navegador nenhum.
    """
    if settings.executar_sem_fila:
        from services.aquecimento import aquecer_navegador_em_segundo_plano

        aquecer_navegador_em_segundo_plano()

    yield


app = FastAPI(title="Motor de Acessibilidade e IA", lifespan=ciclo_de_vida)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

if settings.modo_aplicativo:
    # No aplicativo, a API escuta so em 127.0.0.1 -- mas o navegador comum da
    # pessoa tambem alcanca 127.0.0.1. Um site malicioso aberto nele poderia
    # tentar usar o aplicativo por um nome de dominio que aponta para ca (o
    # truque se chama "DNS rebinding"). Aceitar so pedidos enderecados a
    # 127.0.0.1 ou localhost fecha essa porta.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])



# As vagas de analise do modo sem fila.
#
# Duas, de proposito: e quantas o worker de producao atende ao mesmo tempo.
# Assim o comportamento local se parece com o do servidor tambem aqui -- a
# terceira analise simultanea espera a vez, em vez de abrir um terceiro
# Chromium dentro do processo da API.
_executor_local = ThreadPoolExecutor(max_workers=2, thread_name_prefix="analise-local")


# Um limitador para cada rota, porque os custos sao diferentes: analise gasta
# memoria do servidor, chat gasta cota da chave do Gemini.
limitador_analises = LimitadorDeUso(
    maximo=settings.rate_limit_analises,
    janela_segundos=settings.rate_limit_analises_janela_s,
    nome="analises",
)

limitador_chat = LimitadorDeUso(
    maximo=settings.rate_limit_chat,
    janela_segundos=settings.rate_limit_chat_janela_s,
    nome="chat",
)


def _minutos(segundos: int) -> str:
    """Converte segundos em texto curto e legivel para o usuario final."""
    if segundos < 60:
        return "menos de um minuto"

    minutos = round(segundos / 60)
    return "cerca de 1 minuto" if minutos == 1 else f"cerca de {minutos} minutos"


def checar_limite(request: Request, limitador: LimitadorDeUso, acao: str):
    """
    Aplica o limite de uso.

    Devolve None quando o pedido pode seguir, ou uma resposta HTTP 429 pronta
    quando o visitante passou do limite.

    No aplicativo nao ha limite: o processador e o da propria pessoa, e quem
    corrige o proprio site analisa muitas vezes seguidas. O limite do chat
    continua existindo -- no servidor, que e para onde a pergunta vai.
    """
    if settings.modo_aplicativo:
        return None

    identificador = identificar_cliente(request)
    veredito = limitador.verificar(identificador)

    if veredito.permitido:
        return None

    logger.warning(
        f"Limite de {limitador.nome} atingido por {identificador}. "
        f"Liberando em ~{veredito.segundos_para_liberar}s."
    )

    return JSONResponse(
        status_code=429,
        headers={"Retry-After": str(veredito.segundos_para_liberar)},
        content={
            "estado": "RECUSADO",
            "codigo_status": "limite_de_uso",
            "mensagem": (
                f"Voce fez {acao} demais em pouco tempo. "
                f"Aguarde {_minutos(veredito.segundos_para_liberar)} e tente novamente."
            ),
        },
    )


class MensagemChat(BaseModel):
    # Sem limite, um POST de alguns MB de texto iria inteiro para o Gemini,
    # na cota pessoal do dono do projeto.
    mensagem: str = Field(
        min_length=1,
        max_length=settings.max_caracteres_mensagem_chat,
    )


class AnaliseRequest(BaseModel):
    # 2048 caracteres e o limite pratico de URL adotado pelos navegadores.
    url: str = Field(
        min_length=1,
        max_length=settings.max_caracteres_url,
    )


def resposta_status(
    estado: str,
    codigo_status: str,
    mensagem: str,
    etapa: str,
    **extras,
) -> dict:
    return {
        "estado": estado,
        "codigo_status": codigo_status,
        "status": mensagem,
        "mensagem": mensagem,
        "etapa": etapa,
        **extras,
    }


@app.get("/")
def home():
    # No aplicativo nao ha Nginx: a propria API entrega a tela, e "/" e ela.
    if settings.modo_aplicativo and settings.pasta_site:
        return FileResponse(
            Path(settings.pasta_site) / "index.html",
            # A tela muda a cada versao do aplicativo; os arquivos de /assets
            # tem o conteudo no nome e podem ficar guardados.
            headers={"Cache-Control": "no-cache"},
        )

    return {"status": "API online, com fila de processamento ativa."}


@app.get("/favicon.svg")
def favicon_aplicativo():
    if settings.modo_aplicativo and settings.pasta_site:
        icone = Path(settings.pasta_site) / "favicon.svg"
        if icone.is_file():
            return FileResponse(icone, media_type="image/svg+xml")

    return JSONResponse(status_code=404, content={"mensagem": "Nao encontrado."})


@app.get("/health")
def health():
    """
    Diz, numa olhada, o que esta funcionando e o que nao esta.

    Serve para tres coisas:
      - o healthcheck do Docker Compose saber se o container esta util;
      - diagnosticar o servidor da faculdade sem precisar entrar por SSH;
      - mostrar na banca que o sistema sabe se autoexaminar.

    Regras seguidas aqui:
      - nunca levanta excecao, mesmo com tudo fora do ar;
      - nunca revela endereco, senha ou string de conexao;
      - a API responde 200 se ELA esta de pe. O corpo diz o que falta.
    """
    componentes = {}

    # ---- Fila (Redis) -----------------------------------------------------
    if settings.modo_aplicativo:
        componentes["fila"] = {
            "ok": True,
            "detalhe": "aplicativo: a analise roda neste computador",
        }
    elif settings.executar_sem_fila:
        componentes["fila"] = {
            "ok": True,
            "detalhe": "modo sem fila (desenvolvimento local)",
        }
    else:
        try:
            with celery_app.connection_for_read() as conexao:
                conexao.ensure_connection(max_retries=0, timeout=3)
            componentes["fila"] = {"ok": True, "detalhe": "respondendo"}
        except Exception as erro:
            logger.warning(f"/health: fila indisponivel ({type(erro).__name__})")
            componentes["fila"] = {"ok": False, "detalhe": type(erro).__name__}

    # ---- Banco de dados ---------------------------------------------------
    banco_ok, banco_detalhe = banco_esta_respondendo()
    componentes["banco"] = {
        "ok": banco_ok,
        "detalhe": banco_detalhe,
        # O banco guarda historico e cache. Se cair, a analise continua
        # funcionando -- por isso ele nao derruba a saude geral.
        "essencial": False,
    }

    # ---- IA ---------------------------------------------------------------
    if settings.modo_aplicativo:
        # A chave nao existe aqui, de proposito: a pergunta vai ao servidor.
        componentes["ia"] = {
            "ok": bool(settings.url_servidor_acessilab),
            "detalhe": "pelo servidor do AcessiLab",
            "essencial": False,
        }
    else:
        componentes["ia"] = {
            "ok": bool(settings.gemini_api_key),
            "detalhe": "chave configurada" if settings.gemini_api_key else "sem chave",
            "essencial": False,
        }

    # ---- Trabalhadores ----------------------------------------------------
    if settings.executar_sem_fila:
        componentes["trabalhadores"] = {
            "ok": True,
            "detalhe": "a analise roda dentro da propria API",
        }
    else:
        try:
            respostas = celery_app.control.ping(timeout=2) or []
            quantidade = len(respostas)
            componentes["trabalhadores"] = {
                "ok": quantidade > 0,
                "detalhe": f"{quantidade} ativo(s)",
            }
        except Exception as erro:
            logger.warning(f"/health: nao consegui contar trabalhadores ({type(erro).__name__})")
            componentes["trabalhadores"] = {"ok": False, "detalhe": type(erro).__name__}

    # A analise so funciona com fila e trabalhador. Banco e IA sao extras.
    pode_analisar = componentes["fila"]["ok"] and componentes["trabalhadores"]["ok"]

    return {
        "status": "ok" if pode_analisar else "degradado",
        "pode_analisar": pode_analisar,
        "ambiente": "aplicativo" if settings.modo_aplicativo else settings.environment,
        "componentes": componentes,
    }


@app.post("/chat")
async def chat_ia(req: MensagemChat, request: Request):
    recusa = checar_limite(request, limitador_chat, "perguntas ao assistente")
    if recusa is not None:
        return recusa

    if settings.modo_aplicativo:
        codigo, corpo = await repassar_pergunta(req.mensagem)
        return JSONResponse(status_code=codigo, content=corpo)

    resposta = await gerar_resposta_chat(req.mensagem)
    return {"resposta": resposta}


MENSAGEM_FILA_INDISPONIVEL = (
    "O servico de analise esta temporariamente indisponivel. "
    "Tente novamente em alguns minutos."
)


def resposta_fila_indisponivel(onde: str, erro: Exception) -> JSONResponse:
    """
    Resposta para quando o Redis (fila e armazenamento de resultado) nao responde.

    Sem isto a excecao sobe sem tratamento e vira um HTTP 500, que o frontend
    mostra como "Erro ao conectar com o servidor Python" -- mensagem que nao
    ajuda ninguem e ainda parece defeito do proprio AcessiLab.

    O detalhe tecnico fica no log, nunca na resposta.
    """
    logger.error(f"Fila indisponivel em {onde}: {type(erro).__name__}: {erro}")

    return JSONResponse(
        status_code=503,
        content={
            "estado": "INDISPONIVEL",
            "codigo_status": "fila_indisponivel",
            "status": MENSAGEM_FILA_INDISPONIVEL,
            "mensagem": MENSAGEM_FILA_INDISPONIVEL,
            "etapa": "erro",
        },
    )


@app.post("/analisar")
async def solicitar_analise(req: AnaliseRequest, request: Request):
    recusa = checar_limite(request, limitador_analises, "analises")
    if recusa is not None:
        return recusa

    # O ticket e escolhido aqui, e nao devolvido pelo Celery.
    #
    # Parece um detalhe, e e o que permite responder na hora nos dois modos:
    # sabendo o numero antes de a tarefa comecar, da para entregar o ticket e
    # deixar a analise correr atras.
    ticket_id = str(uuid.uuid4())

    url = req.url

    if settings.modo_aplicativo:
        # "C:\Users\aluno\site\index.html" vira file:///C:/Users/...
        # Feito aqui, e nao no analisador, para o relatorio ja mostrar o
        # endereco que de fato foi aberto.
        url = normalizar_endereco_local(url)

    try:
        if settings.executar_sem_fila:
            # ----------------------------------------------------------------
            # MODO SEM FILA (so desenvolvimento local)
            #
            # Sem Redis, `apply_async` nao enfileira nada: ele EXECUTA a analise
            # ali mesmo, e so volta quando ela termina. Era isso que fazia o
            # POST ficar preso de 4 a 10 segundos enquanto a tela mostrava uma
            # frase parada -- e o que dava a impressao de travamento.
            #
            # Jogando a execucao para um punhado de threads, a resposta sai na
            # hora e o frontend passa a acompanhar pelo mesmo /analisar/status
            # de sempre. Nao ha rota nova nem registro proprio: o resultado e o
            # progresso continuam saindo do AsyncResult, porque o Celery guarda
            # os dois mesmo em modo eager (`task_store_eager_result`).
            #
            # Duas vagas, como o worker de producao: mais que isso seriam varios
            # Chromium dentro do processo da API.
            _executor_local.submit(
                tarefa_analisar_site.apply_async,
                args=[url],
                task_id=ticket_id,
            )
        else:
            # `.apply_async()` fala com o Redis, e isso e uma espera de rede.
            # Chamado direto aqui dentro, ele prende o laco de eventos: enquanto
            # espera, NENHUM outro pedido e atendido -- nem o /analisar/status
            # que o frontend usa para acompanhar.
            #
            # Com o Redis saudavel sao milissegundos e ninguem nota. O problema
            # e justamente quando ele nao esta: a espera vira segundos, e a API
            # inteira congela junto, em vez de so este pedido falhar.
            await asyncio.to_thread(
                tarefa_analisar_site.apply_async,
                args=[url],
                task_id=ticket_id,
            )
    except Exception as erro:
        return resposta_fila_indisponivel("POST /analisar", erro)

    return {
        "estado": "RECEIVED",
        "codigo_status": "analise_enfileirada",
        "mensagem": "Analise recebida e colocada na fila.",
        "ticket_id": ticket_id,
    }


@app.get("/analisar/{ticket_id}/captura")
def obter_captura(ticket_id: str):
    """
    Entrega a foto da pagina analisada.

    A imagem fica FORA do resultado da analise de proposito. Uma captura de
    pagina longa passa facil de 5 MB, e o resultado da tarefa e guardado no
    Redis -- mandar a imagem junto encheria a memoria dele.

    Aqui ela e servida como arquivo, e so quando o painel do site e aberto.
    """
    try:
        caminho = caminho_da_captura(ticket_id)
    except ValueError:
        return JSONResponse(
            status_code=400,
            content={"mensagem": "Identificador de captura invalido."},
        )

    if not caminho.exists():
        return JSONResponse(
            status_code=404,
            content={
                "mensagem": (
                    "A imagem desta analise nao esta mais disponivel. "
                    "Analise o site novamente para gerar uma nova."
                )
            },
        )

    return FileResponse(
        caminho,
        media_type="image/png",
        # A imagem nunca muda para um mesmo ticket, entao o navegador pode
        # guardar. Ela e apagada do servidor depois de algumas horas.
        headers={"Cache-Control": "private, max-age=3600"},
    )


@app.get("/analisar/status/{ticket_id}")
async def checar_status_analise(ticket_id: str):
    # O `app=` e obrigatorio, e nao decoracao.
    #
    # Sem ele, o AsyncResult procura a aplicacao Celery numa variavel global do
    # Celery que e POR THREAD. Se este handler rodar numa thread diferente
    # daquela onde o celery_app foi criado, a busca falha e cai numa aplicacao
    # padrao sem backend nenhum -- e toda consulta de status quebra com
    # "DisabledBackend object has no attribute _get_task_meta_for".
    #
    # Hoje funciona por coincidencia de threading. Passar o app explicitamente
    # remove a coincidencia. Encontrado pelos testes da Etapa 1.
    resultado_tarefa = AsyncResult(ticket_id, app=celery_app)

    # Ler o estado ja conversa com o Redis. Se ele estiver fora do ar, esta
    # leitura estoura -- e o frontend fica perguntando de 2 em 2 segundos,
    # tomando erro 500 a cada vez.
    try:
        estado_atual = resultado_tarefa.state
    except Exception as erro:
        return resposta_fila_indisponivel(f"GET /analisar/status/{ticket_id}", erro)

    if estado_atual == "PENDING":
        return resposta_status(
            estado="PENDING",
            codigo_status="aguardando_fila",
            mensagem="Sua analise esta na fila. Assim que o servidor estiver livre, ela sera iniciada.",
            etapa="fila",
        )

    if estado_atual == "STARTED":
        return resposta_status(
            estado="STARTED",
            codigo_status="worker_iniciado",
            mensagem="O servidor comecou a preparar sua analise.",
            etapa="iniciando",
        )

    if estado_atual == "PROGRESS":
        progresso = resultado_tarefa.info

        if not isinstance(progresso, dict):
            progresso = {}

        return resposta_status(
            estado="PROGRESS",
            codigo_status=progresso.get("codigo_status", "analise_em_andamento"),
            mensagem=progresso.get("mensagem", "Processando analise de acessibilidade..."),
            etapa=progresso.get("etapa", "processando"),
            # O relatorio fica pronto antes da foto da pagina, e a foto leva
            # mais de um segundo. Mandar a lista assim que ela existe deixa a
            # tela util enquanto o resto termina; o SUCCESS depois traz o
            # resultado completo, ja com a captura.
            #
            # Quando ainda nao ha relatorio, o campo simplesmente nao vem.
            **(
                {"resultado_parcial": progresso["resultado_parcial"]}
                if progresso.get("resultado_parcial")
                else {}
            ),
        )

    if estado_atual == "SUCCESS":
        return resposta_status(
            estado="SUCCESS",
            codigo_status="analise_concluida",
            mensagem="Analise concluida.",
            etapa="finalizado",
            resultado=resultado_tarefa.result,
        )

    if estado_atual == "FAILURE":
        return resposta_status(
            estado="FAILURE",
            codigo_status="falha_worker",
            mensagem="Nao foi possivel concluir a analise por uma falha interna.",
            etapa="erro",
            erro=str(resultado_tarefa.info),
        )

    return resposta_status(
        estado=estado_atual,
        codigo_status="estado_desconhecido",
        mensagem="A analise esta em um estado inesperado. Aguarde alguns instantes.",
        etapa="desconhecido",
    )


# ---------------------------------------------------------------------------
# A tela, no aplicativo
#
# No servidor, quem entrega a tela e o Nginx (nginx.conf), e isto nao roda. No
# aplicativo nao ha Nginx: a API entrega os arquivos de `npm run build` ela
# mesma, e a tela fala com /analisar e /chat no mesmo endereco -- exatamente
# como no servidor, sem a tela precisar saber em qual dos dois esta.
#
# Montado por ultimo de proposito: as rotas da API acima tem preferencia.
# ---------------------------------------------------------------------------
if settings.modo_aplicativo and settings.pasta_site:
    app.mount(
        "/assets",
        StaticFiles(directory=Path(settings.pasta_site) / "assets"),
        name="assets",
    )
