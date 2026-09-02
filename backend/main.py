from celery.result import AsyncResult
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from core.config import settings
from core.logging_config import get_logger, setup_logging
from core.rate_limit import LimitadorDeUso, identificar_cliente
from celery_app import celery_app
from services.ai_service import gerar_resposta_chat
from tasks import tarefa_analisar_site


setup_logging()

logger = get_logger("API")

app = FastAPI(title="Motor de Acessibilidade e IA")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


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
    """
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
    return {"status": "API online, com fila de processamento ativa."}


@app.post("/chat")
async def chat_ia(req: MensagemChat, request: Request):
    recusa = checar_limite(request, limitador_chat, "perguntas ao assistente")
    if recusa is not None:
        return recusa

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

    try:
        tarefa = tarefa_analisar_site.delay(req.url)
    except Exception as erro:
        return resposta_fila_indisponivel("POST /analisar", erro)

    return {
        "estado": "RECEIVED",
        "codigo_status": "analise_enfileirada",
        "mensagem": "Analise recebida e colocada na fila.",
        "ticket_id": tarefa.id,
    }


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
