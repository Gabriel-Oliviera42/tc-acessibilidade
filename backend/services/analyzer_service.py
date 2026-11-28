import asyncio
import json
import time
import urllib.parse
from datetime import datetime, timezone, timedelta

from axe_playwright_python.async_playwright import Axe
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError

from core.config import settings
from core.logging_config import get_logger
from core.url_guard import validar_url_para_analise
from services.captura_service import capturar_pagina_marcada, limpar_capturas_antigas
from database import obter_colecao_analises


logger = get_logger("Analisador")


def log_motor(mensagem: str) -> None:
    logger.info(mensagem)


MENSAGEM_ERRO_ANALISE = (
    "Nao conseguimos concluir a analise deste site agora. "
    "Ele pode estar demorando demais para responder, bloqueando navegadores "
    "automaticos ou exigindo mais recursos do que o servidor disponivel. "
    "Tente novamente mais tarde ou teste outra URL."
)


def montar_erro_analise(codigo: str, mensagem: str, detalhe_tecnico: str = "") -> dict:
    """
    Monta o erro que vai para o navegador do usuario.

    `detalhe_tecnico` e recebido de proposito, mas NAO entra no retorno: ele e
    registrado no log do servidor, onde e util para quem mantem o sistema, e
    fica fora da resposta HTTP, onde so serviria para informar quem quer atacar.
    Regra do AGENTS.md: "detalhes tecnicos devem aparecer nos logs".
    """
    if detalhe_tecnico:
        logger.warning(f"[{codigo}] detalhe tecnico (nao enviado ao usuario): {detalhe_tecnico}")

    return {
        "status": "erro",
        "codigo_erro": codigo,
        "mensagem": mensagem,
        "error": mensagem,
    }


# As etapas reais por que uma analise passa, na ordem em que acontecem.
# Cada uma so e anunciada quando o trabalho dela vai comecar de verdade -- o
# ponto da Etapa 3.1 e justamente parar de prometer progresso que nao existe.
ETAPAS = {
    "validando_endereco": "Conferindo o endereco informado.",
    "iniciando_navegador": "Abrindo o navegador de analise.",
    "carregando_pagina": "Carregando a pagina do site.",
    "executando_axe": "Procurando problemas de acessibilidade.",
    "montando_relatorio": "Montando o relatorio.",
    "capturando_pagina": "Tirando uma foto da pagina para marcar os problemas.",
}


async def executar_analise_completa(
    url: str,
    ao_progredir=None,
    ticket_id: str = "",
    ao_ter_relatorio=None,
):
    """
    Analisa a acessibilidade de uma pagina.

    `ao_progredir` e opcional e recebe (etapa, mensagem) a cada passo real. O
    worker usa isso para o usuario ver onde a analise esta; nos testes fica
    None e nada muda.

    `ticket_id` nomeia o arquivo da captura da pagina. Vazio desliga a captura,
    que e o caso dos testes e de qualquer chamada direta ao analisador.
    """
    tempo_inicio_total = time.time()

    def avisar(etapa: str) -> None:
        """Comunica progresso sem nunca deixar isso derrubar a analise."""
        if ao_progredir is None:
            return
        try:
            ao_progredir(etapa, ETAPAS[etapa])
        except Exception as erro:
            log_motor(f"Falha ao publicar progresso ({etapa}): {erro}")

    log_motor("Iniciando analise")
    log_motor(f"URL solicitada: {url}")

    if settings.captura_ativa:
        limpar_capturas_antigas()

    avisar("validando_endereco")

    # A resolucao de DNS e bloqueante; roda fora do laco de eventos para nao
    # travar o worker enquanto espera a resposta do servidor de nomes.
    #
    # E o passo mais imprevisivel da analise inteira, e ate agora era o unico
    # sem medicao. Perguntar o endereco de um dominio costuma levar
    # milissegundos, mas depende de um servidor de nomes que nao e nosso: se
    # ele estiver lento, ou se o dominio nao existir e a resposta vier por
    # tentativa e erro, sao segundos -- antes de o navegador sequer abrir.
    t_dns = time.time()
    validacao = await asyncio.to_thread(
        validar_url_para_analise, url, modo_aplicativo=settings.modo_aplicativo
    )
    t_dns = time.time() - t_dns

    if not validacao.permitido:
        log_motor(
            f"ABORTADO na validacao [{validacao.codigo}] apos {t_dns:.3f}s. "
            f"Enderecos resolvidos: {validacao.enderecos_resolvidos or 'nenhum'}"
        )
        return montar_erro_analise(validacao.codigo, validacao.mensagem)

    parsed_url = urllib.parse.urlparse(url)
    log_motor(
        f"URL validada em {t_dns:.3f}s. Dominio alvo: {parsed_url.netloc} "
        f"-> {', '.join(validacao.enderecos_resolvidos)}"
    )

    try:
        async with async_playwright() as p:
            avisar("iniciando_navegador")

            t_passo = time.time()
            log_motor("Iniciando Chromium...")

            browser = await p.chromium.launch(
                headless=True,
                args=["--disable-gpu", "--no-sandbox", "--disable-dev-shm-usage"],
            )

            # try/finally em vez de fechar o navegador em cada caminho de
            # saida. Antes havia seis "await browser.close()" espalhados, e
            # bastava um erro entre eles para deixar um Chromium orfao comendo
            # a memoria do servidor. Agora o fechamento acontece sempre.
            try:
                context = await browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
                )
                page = await context.new_page()

                log_motor(f"Navegador isolado com sucesso! (Criado em: {time.time() - t_passo:.3f}s)")

                # Registra tentativas de sair para endereco interno via
                # redirecionamento. Ler depois do goto para montar a resposta.
                redirecionamentos_bloqueados = []

                async def interceptar_rotas(route):
                    requisicao = route.request

                    if requisicao.resource_type in settings.blocked_resource_types:
                        await route.abort()
                        return

                    # Um site publico pode responder "302 -> http://169.254.169.254".
                    # A validacao inicial nao ve isso, porque so olhou a URL digitada.
                    # Cada navegacao nova e revalidada aqui, antes de sair o pedido.
                    if requisicao.is_navigation_request():
                        checagem = await asyncio.to_thread(
                            validar_url_para_analise,
                            requisicao.url,
                            modo_aplicativo=settings.modo_aplicativo,
                        )

                        if not checagem.permitido:
                            redirecionamentos_bloqueados.append(requisicao.url)
                            log_motor(
                                f"REDIRECIONAMENTO BLOQUEADO [{checagem.codigo}]: "
                                f"{requisicao.url}"
                            )
                            await route.abort()
                            return

                    await route.continue_()

                await page.route("**/*", interceptar_rotas)

                avisar("carregando_pagina")

                t_passo = time.time()
                log_motor("Disparando requisicao ao dominio...")

                timeout_segundos = settings.analysis_timeout_ms // 1000

                try:
                    resposta_pagina = await page.goto(
                        url,
                        wait_until="load",
                        timeout=settings.analysis_timeout_ms,
                    )
                except PlaywrightTimeoutError:
                    log_motor(f"TIMEOUT FATAL: servidor alvo nao carregou em {timeout_segundos}s.")
                    return montar_erro_analise(
                        "timeout_carregamento",
                        (
                            f"O site demorou mais de {timeout_segundos} segundos para responder. "
                            "Tente novamente mais tarde ou teste uma URL mais leve."
                        ),
                    )
                except Exception as e:
                    # Abortar um redirecionamento faz o proprio goto falhar. Se foi
                    # a nossa protecao que abortou, o usuario merece saber o motivo
                    # real em vez da mensagem generica de falha de rede.
                    if redirecionamentos_bloqueados:
                        log_motor(
                            "ABORTADO: o site redirecionou para endereco interno "
                            f"({redirecionamentos_bloqueados[-1]})."
                        )
                        return montar_erro_analise(
                            "url_bloqueada",
                            (
                                "Este site redireciona para um endereco de rede interna, "
                                "que nao pode ser analisado."
                            ),
                        )

                    log_motor(f"FALHA DE REDE: {str(e)}")
                    return montar_erro_analise(
                        "falha_acesso_site",
                        MENSAGEM_ERRO_ANALISE,
                        str(e),
                    )

                # Ultima linha de defesa: mesmo com tudo acima, confere onde a
                # pagina realmente parou depois da cadeia de redirecionamentos.
                checagem_final = await asyncio.to_thread(
                    validar_url_para_analise,
                    page.url,
                    modo_aplicativo=settings.modo_aplicativo,
                )

                if not checagem_final.permitido:
                    log_motor(f"ABORTADO: URL final e interna ({page.url}).")
                    return montar_erro_analise(
                        "url_bloqueada",
                        (
                            "Este site redireciona para um endereco de rede interna, "
                            "que nao pode ser analisado."
                        ),
                    )

                status_http = resposta_pagina.status if resposta_pagina else 0
                titulo_pagina = await page.title()
                peso_html_bytes = len(await page.content())

                log_motor(f"DOM capturado! Titulo: '{titulo_pagina[:30]}...'")
                log_motor(
                    f"      -> Status HTTP: {status_http} | "
                    f"Tamanho: {peso_html_bytes / 1024:.2f} KB "
                    f"(Navegacao: {time.time() - t_passo:.3f}s)"
                )

                avisar("executando_axe")

                t_passo = time.time()
                log_motor("Usando AxeCore e mapeando elementos WCAG...")

                try:
                    results = await Axe().run(page)
                except Exception as e:
                    log_motor(f"FALHA AO EXECUTAR AXECORE: {str(e)}")
                    return montar_erro_analise(
                        "falha_axecore",
                        "A pagina abriu, mas nao foi possivel concluir a verificacao de acessibilidade.",
                        str(e),
                    )

                log_motor(f"Analise WCAG concluida! (Processamento: {time.time() - t_passo:.3f}s)")

                avisar("montando_relatorio")

                t_passo = time.time()
                log_motor("Mapeando raw JSON para estrutura relacional da API...")

                violation_data = results.response.get("violations", [])
                relatorio_limpo = []
                contagem_impacto = {"critical": 0, "serious": 0, "moderate": 0, "minor": 0}
                total_elementos_afetados = 0

                for erro in violation_data:
                    impacto = erro.get("impact", "minor")
                    if impacto in contagem_impacto:
                        contagem_impacto[impacto] += 1

                    for node in erro.get("nodes", []):
                        relatorio_limpo.append({
                            # A chave liga este item ao retangulo desenhado
                            # sobre a captura. Precisa ser montada exatamente
                            # como em captura_service.montar_seletores().
                            "chave": f"{erro['id']}#{total_elementos_afetados}",
                            "id": erro["id"],
                            "impacto": node.get("impact", impacto),
                            "descricao": erro.get("description", "Sem descricao"),
                            "ajuda": erro.get("help", "Sem ajuda"),
                            "elemento_html": node.get("html", "N/A"),
                            # O AxeCore ja devolve o link da documentacao e os
                            # criterios WCAG violados, e o codigo jogava fora.
                            # Numa ferramenta de acessibilidade, nao mostrar o
                            # criterio e dinheiro na mesa. Nao muda contagem
                            # nenhuma, entao nao mexe nos documentos.
                            "ajuda_url": erro.get("helpUrl", ""),
                            "wcag": [
                                marcador for marcador in erro.get("tags", [])
                                if marcador.startswith("wcag")
                            ],
                        })
                        total_elementos_afetados += 1

                log_motor(
                    f"Limpeza finalizada: {len(violation_data)} regras violadas / "
                    f"{total_elementos_afetados} elementos afetados. "
                    f"(Tempo: {time.time() - t_passo:.4f}s)"
                )

                tempo_total_segundos = time.time() - tempo_inicio_total
                log_motor("Montando BSON para persistencia no Banco de Dados...")

                colecao_analises = obter_colecao_analises()

                if colecao_analises is not None:
                    documento = {
                        "versao_documento": "1.2",
                        "url_analisada": url,
                        "titulo_pagina": titulo_pagina,
                        "status_http": status_http,
                        "tamanho_pagina_kb": round(peso_html_bytes / 1024, 2),
                        "data_hora": datetime.now(timezone(timedelta(hours=-3))),
                        "tempo_total_segundos": round(tempo_total_segundos, 3),
                        "resumo_erros": {
                            "regras_violadas": len(violation_data),
                            "total_elementos": total_elementos_afetados,
                            "gravidade": contagem_impacto,
                        },
                    }

                    tamanho_json_bytes = len(json.dumps(documento, default=str).encode("utf-8"))
                    log_motor(f"RESUMO: {documento['resumo_erros']}")
                    log_motor(f"PESO DO PAYLOAD DE BANCO: ~{tamanho_json_bytes} bytes")

                    try:
                        t_db = time.time()
                        resultado_db = colecao_analises.insert_one(documento)
                        log_motor(
                            f"Gravado no Mongo! (ID gerado: {resultado_db.inserted_id}) "
                            f"- Ping DB: {time.time() - t_db:.3f}s"
                        )
                    except Exception as db_err:
                        log_motor(f"FALHA AO GRAVAR NO MONGODB: {db_err}")
                else:
                    log_motor("ATENCAO: Banco de dados inativo. O registro sera descartado.")

                # ------------------------------------------------------------
                # O relatorio esta pronto AQUI. A foto ainda nao -- e ela nao
                # muda nem um item da lista.
                #
                # Segurar a resposta ate a foto ficar pronta custava de 1,1 a
                # 1,6 segundo em cima do tempo que a pessoa espera olhando a
                # tela, por uma imagem que ela nem esta vendo: o painel do site
                # comeca fechado, de proposito.
                #
                # Entao o relatorio e publicado agora, a tela ja pode mostra-lo,
                # e a foto continua sendo feita atras. Quem ligar o painel antes
                # de ela terminar ve "preparando a foto", e nao um erro.
                # ------------------------------------------------------------
                relatorio_sem_foto = {
                    "status": "sucesso",
                    "url": url,
                    "titulo": titulo_pagina,
                    "total_erros": len(relatorio_limpo),
                    "erros": relatorio_limpo,
                    "captura": None,
                }

                vai_fotografar = bool(ticket_id and settings.captura_ativa)

                if vai_fotografar:
                    avisar("capturando_pagina")

                # O relatorio e publicado DEPOIS do aviso de etapa, e a ordem
                # nao e detalhe: os dois escrevem no mesmo lugar (o estado da
                # tarefa), e quem escreve por ultimo e o que a tela le. Na
                # primeira versao o aviso vinha depois e apagava o relatorio
                # um instante apos ele ser publicado.
                if ao_ter_relatorio is not None:
                    try:
                        ao_ter_relatorio(relatorio_sem_foto)
                        log_motor(
                            "Relatorio publicado antes da foto "
                            f"({time.time() - tempo_inicio_total:.3f}s ate aqui)."
                        )
                    except Exception as erro:
                        # Publicar cedo e um ganho de conforto. Se falhar, a
                        # analise segue e o resultado sai inteiro no fim.
                        log_motor(f"Nao consegui publicar o relatorio adiantado: {erro}")

                # A captura acontece DEPOIS de tudo acima: o resultado da
                # analise ja esta calculado e nao e mais influenciado por nada
                # que a segunda passada faca com a pagina.
                captura = None

                if vai_fotografar:
                    captura = await capturar_pagina_marcada(
                        page, url, violation_data, ticket_id
                    )

                log_motor(f"Sucesso! Ciclo encerrado em {time.time() - tempo_inicio_total:.3f} segundos.")

                return {
                    "status": "sucesso",
                    "url": url,
                    "titulo": titulo_pagina,
                    "total_erros": len(relatorio_limpo),
                    "erros": relatorio_limpo,
                    "captura": captura,
                }

            finally:
                t_fechar = time.time()
                try:
                    await browser.close()
                    log_motor(
                        "Navegador destruido, limpando processo da RAM... "
                        f"({time.time() - t_fechar:.3f}s)"
                    )
                except Exception as erro_fechamento:
                    # Fechar o navegador nao pode mascarar o erro original.
                    log_motor(f"Falha ao fechar o navegador: {erro_fechamento}")
    except Exception as e:
        log_motor("ERRO CRITICO NAO TRATADO NO MOTOR")
        log_motor(f"Trace: {str(e)}")
        return montar_erro_analise(
            "erro_interno_motor",
            "Ocorreu um erro interno durante a analise. Tente novamente mais tarde.",
            str(e),
        )
