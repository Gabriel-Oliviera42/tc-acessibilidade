import re
import asyncio
import time
from datetime import datetime, timezone, timedelta

from google import genai
from google.genai import types
from tenacity import (
    retry,
    wait_random_exponential,
    stop_after_attempt,
    retry_if_exception,
)

from core.config import settings
from core.logging_config import get_logger
from database import obter_colecao_cache_ia


logger = get_logger("IA")

API_KEY = settings.gemini_api_key

# O `timeout` nao e detalhe de configuracao: sem ele o SDK espera para sempre.
#
# Se o Gemini parasse de responder sem fechar a conexao -- rede ruim, incidente
# do lado deles --, o pedido ficava pendurado indefinidamente: a conversa
# girando na tela de quem perguntou, e uma thread do servidor presa junto. Nao
# havia teto em lugar nenhum do caminho do chat.
client = (
    genai.Client(
        api_key=API_KEY,
        http_options=types.HttpOptions(timeout=settings.gemini_timeout_ms),
    )
    if API_KEY
    else None
)

MODELOS_PERMITIDOS = settings.gemini_modelos

logger.info(f"Modelos configurados: {', '.join(MODELOS_PERMITIDOS)}")


PROMPT_SISTEMA = """
Aja como especialista em WCAG. 

REGRA DE RESPOSTA:
1. Se o usuário relatar um erro ou enviar código, use EXATAMENTE este formato:
### Diagnóstico
(Máx 2 frases explicando o erro)
### Como Corrigir
(Ação direta)
**Código Original:**
```html
(código com erro)
```
**Código Corrigido:**
```html
(código acessível)
```

2. Se for uma dúvida geral ou bate-papo, responda naturalmente de forma clara e concisa, ignorando o formato acima.
"""


# Separa as instruções do sistema da mensagem de quem está perguntando.
# Fixo (e não os.linesep) de propósito: o prompt precisa ser byte a byte igual
# no Windows e no Linux, senão a mesma pergunta geraria entradas diferentes no
# cache dependendo de onde o sistema roda.
SEPARADOR_DO_PROMPT = "\n\nMensagem do Usuário/Sistema: "


def log_IA(mensagem: str) -> None:
    logger.info(mensagem)


# ---------------------------------------------------------------------------
# Classificação de erro da IA
# ---------------------------------------------------------------------------
#
# Isto decide se vale a pena esperar e tentar de novo, ou se é melhor pular
# direto para o próximo modelo da lista. Errar aqui faz o fallback entre
# modelos — o que mantém o chat de pé — parar de funcionar sem ninguém notar.
#
# A versão anterior procurava "429", "503" e "404" como texto solto em qualquer
# lugar da mensagem. Um erro cujo texto fosse "falha ao processar 429 bytes"
# era lido como cota estourada, e o sistema ficava esperando à toa.
#
# Agora a ordem é: o código estruturado da exceção primeiro; depois o nome do
# status; depois o código no INÍCIO da mensagem, que é como o SDK a formata.
# Número solto no meio do texto deixou de valer.

STATUS_POR_CODIGO = {
    429: ("resource_exhausted", "quota"),
    503: ("unavailable",),
    404: ("not_found",),
}


def _codigo_estruturado(exception: Exception):
    """Lê o código HTTP que o SDK do Gemini anexa à exceção, quando existe."""
    codigo = getattr(exception, "code", None)

    if isinstance(codigo, int) and 100 <= codigo <= 599:
        return codigo

    return None


def codigo_do_erro(exception: Exception):
    """
    Descobre o código HTTP de um erro da IA. Devolve None quando não dá.

    Nunca levanta exceção: é chamada dentro de tratamento de erro.
    """
    codigo = _codigo_estruturado(exception)
    if codigo is not None:
        return codigo

    texto = str(exception).lower()

    # `status` vem preenchido pelo SDK com nomes como "RESOURCE_EXHAUSTED".
    status = str(getattr(exception, "status", "") or "").lower()

    for numero, nomes in STATUS_POR_CODIGO.items():
        if status and any(nome in status for nome in nomes):
            return numero

    # O SDK formata a mensagem como "<codigo> <STATUS>. <detalhes>", então o
    # código no início é confiável. No meio do texto, não é.
    match = re.match(r"\s*(\d{3})\b", texto)
    if match:
        numero = int(match.group(1))
        if 100 <= numero <= 599:
            return numero

    for numero, nomes in STATUS_POR_CODIGO.items():
        if any(nome in texto for nome in nomes):
            return numero

    return None


def erro_de_limite(exception: Exception) -> bool:
    """Cota estourada. Vale esperar e tentar de novo."""
    eh_limite = codigo_do_erro(exception) == 429

    if eh_limite:
        logger.warning("Limite de cota detectado.")

    return eh_limite


def erro_indisponivel(exception: Exception) -> bool:
    """Modelo sobrecarregado. Vale tentar o próximo da lista."""
    eh_indisponivel = codigo_do_erro(exception) == 503

    if eh_indisponivel:
        logger.warning("Modelo temporariamente indisponível/sobrecarregado.")

    return eh_indisponivel


def erro_modelo_invalido(exception: Exception) -> bool:
    """Modelo aposentado pelo Google. Não adianta insistir nele."""
    eh_invalido = codigo_do_erro(exception) == 404

    if eh_invalido:
        logger.warning("Modelo inválido ou não disponível nesta API.")

    return eh_invalido


@retry(
    wait=wait_random_exponential(multiplier=2, max=15),
    stop=stop_after_attempt(3),
    retry=retry_if_exception(erro_de_limite),
    reraise=True,
)
async def chamar_api_gemini_async(modelo_escolhido: str, prompt_final: str):
    return await client.aio.models.generate_content(
        model=modelo_escolhido,
        contents=prompt_final,
    )


# ---------------------------------------------------------------------------
# Rede de segurança: descobrir modelos quando os configurados acabarem
# ---------------------------------------------------------------------------
#
# A lista de GEMINI_MODELOS é o caminho rápido e continua sendo tentada
# primeiro. O problema é o dia em que o Google aposentar TODOS os modelos da
# lista: hoje o chat simplesmente para, e só volta quando alguém entra no
# servidor e edita o `.env` na mão. Sem alarme, sem e-mail — você descobre
# quando um usuário reclama, ou na hora da apresentação.
#
# Este último recurso pergunta ao próprio Google quais modelos existem agora.
# Só entra em ação quando o caminho normal já falhou por completo, então o
# risco é mínimo.

# Descobrir modelos custa uma chamada extra. Guardamos o resultado por um tempo
# para não repetir a consulta a cada mensagem enquanto o `.env` estiver velho.
_modelos_descobertos: list = []
_descoberta_em: float = 0.0
TEMPO_DE_CACHE_DA_DESCOBERTA_S = 15 * 60


def _serve_para_conversar(nome: str) -> bool:
    """
    Filtra a lista bruta da API.

    Ela traz modelos de embedding, de imagem e versões experimentais, que não
    servem para o chat. Ficamos com o que é claramente de texto e estável.
    """
    nome = nome.lower()

    if not nome.startswith("gemini"):
        return False

    descartar = ("embedding", "aqa", "vision", "image", "tts", "live", "native-audio")
    return not any(termo in nome for termo in descartar)


async def descobrir_modelos_disponiveis() -> list:
    """
    Pergunta ao Google quais modelos existem. Devolve [] se não der.

    Nunca levanta exceção: é o último recurso de um caminho que já falhou.
    """
    global _modelos_descobertos, _descoberta_em

    agora = time.time()

    if _modelos_descobertos and (agora - _descoberta_em) < TEMPO_DE_CACHE_DA_DESCOBERTA_S:
        return _modelos_descobertos

    if client is None:
        return []

    try:
        log_IA("Consultando a API do Gemini para descobrir modelos disponíveis...")

        pagina = await client.aio.models.list()

        nomes = []
        for modelo in pagina:
            # A API devolve "models/gemini-x"; a chamada aceita as duas formas.
            nome = (getattr(modelo, "name", "") or "").removeprefix("models/")
            if nome and _serve_para_conversar(nome):
                nomes.append(nome)

        _modelos_descobertos = nomes
        _descoberta_em = agora

        log_IA(f"Modelos descobertos: {', '.join(nomes) if nomes else 'nenhum'}")
        return nomes

    except Exception as erro:
        logger.error(f"Não foi possível descobrir modelos: {erro}")
        return []


async def gerar_resposta_chat(mensagem_usuario: str) -> dict:
    log_IA("Iniciando processamento de nova mensagem.")

    if not API_KEY:
        # O detalhe fica no log, onde é útil para quem mantém o sistema.
        logger.error(
            "Chave da API Gemini ausente: defina GEMINI_API_KEY no backend/.env "
            "para o assistente funcionar."
        )

        # Para o usuário, uma frase que ele entende e que não expõe como o
        # sistema é feito por dentro. Regra do AGENTS.md: detalhe técnico vai
        # para o log, não para a tela.
        return {
            "status": "erro",
            "mensagem": (
                "O assistente de IA não está disponível no momento. "
                "A análise de acessibilidade continua funcionando normalmente."
            ),
        }

    # O PyMongo e sincrono: chamado direto aqui dentro, ele TRAVA o laco de
    # eventos do FastAPI ate o Atlas responder -- e todas as outras requisicoes
    # ficam esperando na porta, inclusive o "ja acabou?" que os outros usuarios
    # perguntam de 2 em 2 segundos. Rodar numa thread resolve.
    colecao_cache_ia = await asyncio.to_thread(obter_colecao_cache_ia)

    if colecao_cache_ia is not None:
        try:
            resposta_salva = await asyncio.to_thread(
                colecao_cache_ia.find_one, {"mensagem": mensagem_usuario}
            )
        except Exception as erro:
            # Cache indisponivel nao pode impedir a resposta: segue para a API.
            logger.warning(f"Nao foi possivel consultar o cache: {erro}")
            resposta_salva = None

        if resposta_salva:
            log_IA("Cache encontrado: resposta recuperada do banco de dados.")
            return {
                "status": "sucesso",
                "modelo_utilizado": "cache_mongodb",
                "dados": resposta_salva["resposta"],
            }

    log_IA("Resposta não encontrada no cache. Preparando chamada à API Gemini.")

    prompt_final = PROMPT_SISTEMA + SEPARADOR_DO_PROMPT + mensagem_usuario
    tempo_inicio = time.time()

    falhas_encontradas = []

    async def tentar(modelos: list, origem: str):
        """
        Tenta os modelos da lista, em ordem, e devolve a resposta do primeiro
        que funcionar. Devolve None se todos falharem.
        """
        for posicao, modelo_atual in enumerate(modelos, start=1):
            try:
                log_IA(f"Tentando modelo [{posicao}/{len(modelos)}] ({origem}): {modelo_atual}.")

                resposta = await chamar_api_gemini_async(modelo_atual, prompt_final)

                log_IA(f"Processamento concluído. Tempo: {time.time() - tempo_inicio:.2f}s.")
                return modelo_atual, resposta

            except Exception as erro:
                codigo = codigo_do_erro(erro)
                falhas_encontradas.append(f"{modelo_atual}={codigo or 'desconhecido'}")

                logger.warning(
                    f"Falha no modelo {modelo_atual} [{codigo or 'desconhecido'}]: "
                    f"{str(erro)[:100]}"
                )

        return None

    # Caminho rápido: a lista do .env.
    tentativa = await tentar(MODELOS_PERMITIDOS, "configurados")

    # Último recurso: perguntar ao Google o que existe hoje.
    #
    # Só chega aqui se TODOS os modelos configurados falharam — o que, na
    # prática, significa que a lista do .env envelheceu. Sem isto, o chat
    # ficaria fora do ar até alguém editar o arquivo no servidor.
    if tentativa is None:
        logger.error(f"Resumo de falhas: {', '.join(falhas_encontradas)}")
        logger.error("Todos os modelos configurados falharam. Tentando descobrir outros.")

        descobertos = [
            nome for nome in await descobrir_modelos_disponiveis()
            if nome not in MODELOS_PERMITIDOS
        ]

        if descobertos:
            # Poucos, para não transformar uma falha em uma enxurrada de
            # chamadas caras.
            tentativa = await tentar(descobertos[:3], "descobertos")

            if tentativa is not None:
                logger.warning(
                    "ATENÇÃO: a lista GEMINI_MODELOS do .env está desatualizada. "
                    f"O modelo que funcionou foi '{tentativa[0]}', descoberto na hora. "
                    "Atualize o .env do servidor quando puder."
                )

    if tentativa is None:
        logger.error("Nenhum modelo respondeu, nem os configurados nem os descobertos.")
        return {
            "status": "erro",
            "mensagem": "Serviço de IA temporariamente indisponível. Tente mais tarde.",
        }

    modelo_utilizado, response = tentativa

    # Resposta vazia e um final possivel, e nao e erro do ponto de vista da API.
    #
    # O Gemini devolve texto vazio quando o filtro de seguranca corta a
    # resposta, quando ela bate no limite de tamanho no meio, ou quando o
    # modelo simplesmente nao produz nada. `response.text` vira None ou "", e
    # isso seguia direto para a tela: um balao em branco, sem explicacao, e --
    # pior -- gravado no cache, fazendo a mesma pergunta responder vazio pelas
    # proximas horas.
    texto = (getattr(response, "text", None) or "").strip()

    if not texto:
        motivo = getattr(
            getattr(response, "prompt_feedback", None), "block_reason", None
        )
        logger.warning(
            f"O modelo {modelo_utilizado} devolveu resposta vazia "
            f"(motivo: {motivo or 'nao informado'}). Nada sera gravado no cache."
        )

        return {
            "status": "erro",
            "mensagem": (
                "O assistente nao conseguiu responder a esta pergunta. "
                "Tente escrever de outro jeito."
            ),
        }

    if colecao_cache_ia is not None:
        try:
            await asyncio.to_thread(
                colecao_cache_ia.insert_one,
                {
                    "mensagem": mensagem_usuario,
                    "resposta": texto,
                    "modelo": modelo_utilizado,
                    # Guardado em UTC porque o índice de expiração do MongoDB
                    # compara com o relógio dele, em UTC. Com data em -03:00 o
                    # cache expiraria 3h atrasado.
                    "data_hora": datetime.now(timezone.utc),
                },
            )
        except Exception as erro:
            # Falhar ao guardar no cache não pode perder a resposta que já
            # temos em mãos.
            logger.warning(f"Não foi possível gravar no cache: {erro}")

    return {
        "status": "sucesso",
        "modelo_utilizado": modelo_utilizado,
        "dados": texto,
    }
