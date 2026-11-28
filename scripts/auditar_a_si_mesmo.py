"""
Roda o AxeCore contra o proprio AcessiLab.

POR QUE ESTE SCRIPT EXISTE
--------------------------
Uma ferramenta que audita acessibilidade precisa passar na propria auditoria.
E o primeiro lugar onde a banca vai cutucar.

O caminho natural -- pedir ao AcessiLab que analise o endereco dele mesmo --
nao funciona no ambiente local: a protecao contra SSRF da Etapa 1 recusa
"localhost", e faz isso certo. No servidor, onde o endereco e publico, a
analise pelo proprio produto funciona normalmente.

Entao aqui usamos exatamente a mesma biblioteca (AxeCore sobre uma pagina
carregada pelo Playwright), so que apontando direto para a pagina local.

USO
    Com o site rodando (scripts\\rodar_local.ps1):

    cd backend
    .venv\\Scripts\\python.exe ..\\scripts\\auditar_a_si_mesmo.py

    Opcional: passar outro endereco.
    .venv\\Scripts\\python.exe ..\\scripts\\auditar_a_si_mesmo.py http://localhost:8081
"""

import asyncio
import sys

from axe_playwright_python.async_playwright import Axe
from playwright.async_api import async_playwright


PADRAO = "http://127.0.0.1:5173/"

# Site publico e estavel que sabidamente tem violacoes de acessibilidade.
# Serve para a tela de relatorio renderizar a lista de problemas de verdade.
SITE_COM_PROBLEMAS = "https://pt.wikipedia.org/wiki/Acessibilidade"

CORES = {
    "critical": "\033[91m",
    "serious": "\033[93m",
    "moderate": "\033[33m",
    "minor": "\033[96m",
}
RESET = "\033[0m"


# Resposta de IA fingida, com bloco de codigo, para auditar o quadro de codigo
# do chat sem depender de chave nem gastar cota.
RESPOSTA_COM_CODIGO = {
    "resposta": {
        "status": "sucesso",
        "modelo_utilizado": "auditoria",
        # Montado por juncao de linhas, e nao com sequencias de escape:
        # fica mais facil de ler e de editar depois.
        "dados": chr(10).join([
            "### Diagnostico",
            "A imagem nao tem texto alternativo.",
            "",
            "### Como Corrigir",
            "Adicione o atributo `alt`.",
            "",
            "**Codigo Corrigido:**",
            "```html",
            '<img src="logo.png" alt="Logotipo da empresa, um circulo azul">',
            "```",
        ]),
    }
}


async def responder_com_codigo(rota):
    await rota.fulfill(json=RESPOSTA_COM_CODIGO)


def relatar(nome_da_tela: str, resposta) -> int:
    """Imprime o resultado de uma tela. Devolve quantas violacoes achou."""
    violacoes = resposta.get("violations", [])
    aprovadas = len(resposta.get("passes", []))

    print()
    print("-" * 74)
    print(f"  TELA: {nome_da_tela}")
    print("-" * 74)

    if not violacoes:
        print(f"  Nenhuma violacao. {aprovadas} regras passaram.")
        return 0

    total_elementos = sum(len(v.get("nodes", [])) for v in violacoes)
    print(f"  {len(violacoes)} regra(s) violada(s), {total_elementos} elemento(s).")
    print(f"  {aprovadas} regras passaram.")
    print()

    ordem = {"critical": 0, "serious": 1, "moderate": 2, "minor": 3}
    violacoes.sort(key=lambda v: ordem.get(v.get("impact") or "minor", 9))

    for violacao in violacoes:
        impacto = violacao.get("impact") or "minor"
        cor = CORES.get(impacto, "")
        nos = violacao.get("nodes", [])

        print(f"  {cor}[{impacto.upper()}]{RESET} {violacao['id']}  ({len(nos)} elemento(s))")
        print(f"      {violacao.get('help', '')}")
        print(f"      {violacao.get('helpUrl', '')}")

        for no in nos[:3]:
            trecho = " ".join((no.get("html") or "").split())[:100]
            print(f"      -> {trecho}")

        if len(nos) > 3:
            print(f"      -> (+{len(nos) - 3} outros)")

        print()

    return len(violacoes)


async def checar_comportamento(pagina) -> int:
    """
    Verifica o que o AxeCore NAO consegue verificar.

    O AxeCore olha o HTML parado. Ele nao sabe dizer se o link de pular
    realmente aparece ao receber foco, nem para onde o foco vai quando o chat
    abre. Essas coisas so aparecem usando o teclado -- e sao justamente as que
    quebram sem ninguem notar.

    Devolve quantas falhas encontrou.
    """
    falhas = 0

    print()
    print("-" * 74)
    print("  COMPORTAMENTO COM TECLADO (fora do alcance do AxeCore)")
    print("-" * 74)

    # 1. O link de pular e o primeiro item da navegacao por teclado?
    #
    # Nao da para fixar o numero de Tabs: dependendo de como a pagina foi
    # servida, o primeiro Tab pode focar o <body> antes de chegar no primeiro
    # elemento focavel de verdade. Servido pelo `npm run dev` sao dois Tabs;
    # servido montado, e um so. Entao a regra e "o link tem que aparecer nos
    # primeiros Tabs, antes de qualquer outro elemento focavel".
    link = {"ehOLink": False, "largura": 0, "altura": 0}

    for _ in range(3):
        await pagina.keyboard.press("Tab")
        await pagina.wait_for_timeout(200)

        atual = await pagina.evaluate(
            """() => {
                const a = document.activeElement;
                const r = a.getBoundingClientRect();
                return {
                    ehOLink: a.tagName === 'A' && a.getAttribute('href') === '#conteudo-principal',
                    ehOBody: a.tagName === 'BODY',
                    largura: Math.round(r.width),
                    altura: Math.round(r.height),
                };
            }"""
        )

        if atual["ehOLink"]:
            link = atual
            break

        # Focar o body ainda nao conta como "passou por outro elemento".
        if not atual["ehOBody"]:
            link = atual
            break

    if not link["ehOLink"]:
        print("  [FALHOU] o link 'pular para o conteudo' nao e o primeiro focavel")
        falhas += 1
    elif link["largura"] < 50 or link["altura"] < 10:
        print(f"  [FALHOU] o link de pular nao aparece ao receber foco "
              f"({link['largura']}x{link['altura']}px)")
        falhas += 1
    else:
        print(f"  [ok] link de pular: primeiro focavel e visivel ao foco "
              f"({link['largura']}x{link['altura']}px)")

    # 2. Enter no link leva o foco para o conteudo?
    await pagina.keyboard.press("Enter")
    await pagina.wait_for_timeout(300)

    destino = await pagina.evaluate("() => document.activeElement.id")

    if destino == "conteudo-principal":
        print("  [ok] Enter no link move o foco para o conteudo principal")
    else:
        print(f"  [FALHOU] Enter no link levou o foco para '{destino}'")
        falhas += 1

    # 3. Abrir o chat leva o foco para o campo de digitar?
    await pagina.click('button[aria-label*="assistente" i]')
    await pagina.wait_for_timeout(500)

    no_campo = await pagina.evaluate(
        """() => {
            const a = document.activeElement;
            return a.tagName === 'INPUT' && (a.getAttribute('aria-label') || '').includes('pergunta');
        }"""
    )

    if no_campo:
        print("  [ok] abrir o chat move o foco para o campo de pergunta")
    else:
        print("  [FALHOU] abrir o chat nao move o foco para o campo")
        falhas += 1

    # 4. Esc fecha o chat e devolve o foco ao botao?
    await pagina.keyboard.press("Escape")
    await pagina.wait_for_timeout(500)

    fechou = await pagina.evaluate(
        """() => !document.querySelector('[role="dialog"]')"""
    )
    voltou = await pagina.evaluate(
        """() => {
            const a = document.activeElement;
            return a.tagName === 'BUTTON' && (a.getAttribute('aria-label') || '').toLowerCase().includes('assistente');
        }"""
    )

    if fechou and voltou:
        print("  [ok] Esc fecha o chat e devolve o foco ao botao que o abriu")
    else:
        print(f"  [FALHOU] Esc: fechou={fechou}, foco voltou ao botao={voltou}")
        falhas += 1

    # 5. Com "reduzir movimento" ligado, o site realmente para de se mexer?
    #
    # Isto nao e detalhe de enfeite. Ha quem sinta enjoo, tontura ou enxaqueca
    # com animacao na tela, e o criterio 2.2.2 da WCAG cobra que movimento
    # continuo possa ser interrompido. Numa ferramenta que audita
    # acessibilidade, ignorar o ajuste do proprio sistema seria contraditorio.
    #
    # O AxeCore nao ve nada disso: ele olha o HTML parado, e uma animacao
    # rodando ou nao rodando tem exatamente o mesmo HTML.
    await pagina.emulate_media(reduced_motion="reduce")
    await pagina.wait_for_timeout(300)

    # O rosto do assistente e o caso mais dificil: parte do movimento e CSS
    # (respiracao, piscada) e parte e JavaScript (as pupilas seguindo o
    # ponteiro). A regra do CSS nao alcanca a segunda.
    await pagina.mouse.move(80, 600)
    await pagina.wait_for_timeout(200)
    await pagina.mouse.move(1200, 120)
    await pagina.wait_for_timeout(300)

    parado = await pagina.evaluate(
        """() => {
            const rosto = document.querySelector('.rosto');
            if (!rosto) return null;
            const pupila = rosto.querySelector('[data-pupila]');
            const duracao = getComputedStyle(rosto).animationDuration;
            return {
                pupilaParada: !pupila.style.transform,
                animacaoDesligada: parseFloat(duracao) < 0.01,
            };
        }"""
    )

    if parado is None:
        print("  [FALHOU] nao achei o rosto do assistente na pagina")
        falhas += 1
    elif parado["pupilaParada"] and parado["animacaoDesligada"]:
        print("  [ok] com 'reduzir movimento': rosto parado e pupilas paradas")
    else:
        print(f"  [FALHOU] 'reduzir movimento' ignorado: {parado}")
        falhas += 1

    # 6. E, parado, o chat continua funcionando?
    #
    # Respeitar o ajuste nao pode custar funcionalidade: quem pediu menos
    # movimento tem de conseguir usar o assistente igual.
    await pagina.click('button[aria-label*="assistente" i]')
    await pagina.wait_for_timeout(400)
    abriu_parado = await pagina.evaluate(
        """() => !!document.querySelector('[role="dialog"]')"""
    )
    await pagina.keyboard.press("Escape")
    await pagina.wait_for_timeout(400)
    fechou_parado = await pagina.evaluate(
        """() => !document.querySelector('[role="dialog"]')"""
    )

    if abriu_parado and fechou_parado:
        print("  [ok] com 'reduzir movimento': o chat continua abrindo e fechando")
    else:
        print(f"  [FALHOU] chat parado: abriu={abriu_parado}, fechou={fechou_parado}")
        falhas += 1

    await pagina.emulate_media(reduced_motion="no-preference")

    return falhas


async def auditar(endereco: str, tema: str = "claro") -> int:
    """
    Audita as telas que o AcessiLab tem, num tema.

    Auditar so a tela inicial daria uma falsa sensacao de aprovacao: a maior
    parte do conteudo -- o relatorio, a lista de problemas, o chat -- so existe
    depois que o usuario interage.
    """
    total_de_violacoes = 0

    # Telas que a auditoria NAO conseguiu medir.
    #
    # Sao diferentes de violacao: violacao e um defeito que achamos; isto e um
    # defeito que talvez exista e nao chegamos a procurar. Contar separado
    # importa porque o fim do relatorio nao pode dizer "nenhuma violacao"
    # quando metade das telas nem abriu -- esse numero vai para a defesa.
    telas_nao_medidas = []

    async with async_playwright() as p:
        navegador = await p.chromium.launch()

        try:
            pagina = await navegador.new_page()

            # O tema e gravado ANTES de abrir a pagina: assim o site ja nasce
            # no tema certo, e nao pisca do claro para o escuro. Sem isto, a
            # auditoria poderia medir o contraste no meio da troca.
            await pagina.goto(endereco, wait_until="load", timeout=30000)
            await pagina.evaluate(
                "(t) => localStorage.setItem('acessilab:tema', t)", tema
            )
            await pagina.reload(wait_until="load", timeout=30000)
            await pagina.wait_for_timeout(1500)

            titulo = await pagina.title()

            confere_tema = await pagina.evaluate(
                "() => document.documentElement.classList.contains('dark')"
            )
            esperado = tema == "escuro"
            if confere_tema != esperado:
                print(f"  [aviso] o tema '{tema}' nao foi aplicado; a auditoria seria enganosa.")
                return 1

            print()
            print("=" * 74)
            print(f"  AUDITORIA DO PROPRIO ACESSILAB  --  TEMA {tema.upper()}")
            print(f"  {endereco}  --  '{titulo}'")
            print("=" * 74)

            axe = Axe()

            # 1. Tela inicial
            total_de_violacoes += relatar(
                "inicial (antes de qualquer analise)",
                (await axe.run(pagina)).response,
            )

            # 1b. Janela de download do aplicativo para Windows
            try:
                await pagina.click('button:has-text("Baixar app")')
                await pagina.wait_for_selector('#titulo-modal-aplicativo', timeout=5000)
                await pagina.wait_for_timeout(300)
                total_de_violacoes += relatar(
                    "janela de download do aplicativo",
                    (await axe.run(pagina)).response,
                )
                await pagina.keyboard.press("Escape")
                await pagina.wait_for_timeout(300)
            except Exception as erro:
                print(f"  [aviso] Nao consegui auditar a janela de download do app: {erro}")
                telas_nao_medidas.append("janela de download do app")

            # 2. Erro de validacao no campo, que substituiu o alert()
            await pagina.click('button[type="submit"]')
            await pagina.wait_for_timeout(600)
            total_de_violacoes += relatar(
                "campo vazio (mensagem de erro no formulario)",
                (await axe.run(pagina)).response,
            )

            # 3. Tela de relatorio, com resultado de verdade.
            #
            # De proposito um site COM problemas: e ele que faz a lista de
            # erros renderizar de verdade -- os cartoes, as etiquetas de
            # gravidade, os botoes "Perguntar a IA" e os blocos de codigo HTML.
            # Auditar um site limpo mostraria so a mensagem "nenhum problema" e
            # daria uma falsa sensacao de aprovacao.
            await pagina.fill('input[type="text"]', SITE_COM_PROBLEMAS)
            await pagina.click('button[type="submit"]')
            try:
                # O formulario compacto so existe na tela de relatorio, entao
                # ele e o sinal confiavel de que a troca de tela aconteceu.
                await pagina.wait_for_selector("#url-analise-compacta", timeout=120000)

                # A analise deu certo, ou parou com erro?
                #
                # Ja aconteceu de ela falhar no meio da auditoria -- por limite
                # de uso, ou porque o site alvo estava fora do ar -- e a
                # auditoria nao perceber: ela ficava dois minutos esperando um
                # cartao de problema que nunca ia aparecer, desistia com um
                # aviso discreto no meio da saida, e as telas seguintes eram
                # puladas em silencio. O relatorio final saia com um numero
                # errado, e numero errado e pior que numero nenhum -- ele vai
                # parar na defesa.
                #
                # Esperar QUALQUER UM dos dois -- o primeiro cartao de problema
                # ou o aviso de erro -- resolve as duas coisas: descobre a
                # falha na hora e diz o que a tela dizia.
                #
                # Nao da para esperar so pela faixa de aviso: ela tambem aparece
                # enquanto a analise corre, dizendo "Status da analise". Quem
                # separa uma coisa da outra e o titulo "Analise interrompida",
                # que so existe no erro.
                await pagina.wait_for_function(
                    """() => Boolean(
                        document.querySelector('article')
                        || [...document.querySelectorAll('section[aria-live] p')]
                             .some(p => p.textContent.includes('Analise interrompida'))
                    )""",
                    timeout=120000,
                )
                await pagina.wait_for_timeout(1200)

                if await pagina.locator("article").count() == 0:
                    aviso = await pagina.locator("section[aria-live='polite']").inner_text()
                    raise RuntimeError(
                        "a analise nao produziu relatorio, entao auditar esta tela "
                        f"seria enganoso. A tela diz: {' '.join(aviso.split())[:140]}"
                    )

                quantos = await pagina.locator("article").count()
                total_de_violacoes += relatar(
                    f"relatorio ({quantos} problemas listados)",
                    (await axe.run(pagina)).response,
                )
            except Exception as erro:
                print()
                print(f"  [aviso] Nao consegui chegar na tela de relatorio: {erro}")
                telas_nao_medidas.append("relatorio")
                print("          O backend esta rodando na porta 8000?")

            # 4. Painel do site aberto, com a foto e os retangulos.
            #
            # Ele comeca fechado, entao sem abrir de proposito a auditoria
            # nunca veria a interface nova -- justamente a que tem mais
            # elementos interativos por metro quadrado.
            try:
                # O painel comeca fechado (para a foto carregar por tras) e
                # volta pela aba na borda.
                await pagina.click('button:has-text("Visual do site")')
                await pagina.wait_for_timeout(4000)

                marcas = await pagina.locator(
                    'section[aria-label="Visual do site"] button[data-chave]'
                ).count()

                total_de_violacoes += relatar(
                    f"painel do site aberto ({marcas} marcacoes sobre a foto)",
                    (await axe.run(pagina)).response,
                )

                # Com um problema escolhido: e o estado com veu, contorno forte
                # e etiqueta destacada -- o que mais mexe em cor e contraste.
                await pagina.click('article:first-of-type button:has-text("Mostrar na foto")')
                await pagina.wait_for_timeout(1500)

                total_de_violacoes += relatar(
                    "painel do site com um problema destacado",
                    (await axe.run(pagina)).response,
                )
            except Exception as erro:
                print(f"  [aviso] Nao consegui abrir o painel do site: {erro}")
                telas_nao_medidas.append("painel do site")

            # 5. Chat aberto, COM uma resposta que tem bloco de codigo.
            #
            # Abrir o chat vazio nao basta: sem chave de IA configurada, nunca
            # havia codigo dentro, e o quadro de codigo do chat passou
            # despercebido na Etapa 6 -- ele tinha o mesmo defeito de rolagem
            # sem acesso por teclado que ja tinha sido corrigido no relatorio.
            #
            # Aqui a resposta da IA e fingida interceptando o pedido, sem
            # depender de chave nem gastar cota. O que se audita e a interface.
            try:
                await pagina.route("**/chat", responder_com_codigo)

                await pagina.click('button[aria-label*="assistente" i]')
                await pagina.wait_for_timeout(600)
                await pagina.fill('input[aria-label*="pergunta" i]', "exemplo")
                await pagina.keyboard.press("Enter")
                await pagina.wait_for_timeout(2500)

                blocos = await pagina.locator('[role="log"] pre, [role="log"] div[tabindex]').count()
                total_de_violacoes += relatar(
                    f"chat aberto (resposta com {blocos} bloco(s) de codigo)",
                    (await axe.run(pagina)).response,
                )
            except Exception as erro:
                print(f"  [aviso] Nao consegui abrir o chat: {erro}")
                telas_nao_medidas.append("chat")

            # 6. O que o AxeCore nao alcanca. Recarrega para comecar do zero.
            await pagina.goto(endereco, wait_until="load", timeout=30000)
            await pagina.wait_for_timeout(1200)
            total_de_violacoes += await checar_comportamento(pagina)

        finally:
            await navegador.close()

    print()
    print("=" * 74)
    if telas_nao_medidas:
        print()
        print(f"  ATENCAO: {len(telas_nao_medidas)} tela(s) nao chegaram a ser medidas:")
        for nome in telas_nao_medidas:
            print(f"    - {nome}")
        print()
        print("  O resultado abaixo vale so para as telas que abriram. Nao use")
        print("  este numero como se fosse a auditoria completa.")
        print()

    if total_de_violacoes == 0 and not telas_nao_medidas:
        print("  RESULTADO: nenhuma violacao e nenhuma falha de teclado.")
    elif total_de_violacoes == 0:
        print("  RESULTADO: nenhuma violacao NAS TELAS MEDIDAS -- auditoria incompleta.")
    else:
        print(f"  RESULTADO: {total_de_violacoes} problema(s) encontrado(s).")
    print("=" * 74)
    print()

    # Auditoria incompleta tambem sai com erro: se ela rodar num gancho de
    # commit ou num script de deploy, "nao consegui medir" nao pode passar como
    # se fosse "esta tudo certo".
    return 0 if (total_de_violacoes == 0 and not telas_nao_medidas) else 1


async def auditar_os_dois_temas(endereco: str) -> int:
    """
    Roda a auditoria no tema claro e no escuro.

    Auditar so um dos dois deixaria metade da interface sem conferencia -- e o
    modo escuro e justamente onde erro de contraste aparece, porque cada cor
    precisa de um par novo. Nos testes desta etapa, dois textos ficaram
    invisiveis no escuro (quase pretos sobre fundo quase preto) sem que nada
    quebrasse no claro.
    """
    total = 0
    for tema in ("claro", "escuro"):
        total += await auditar(endereco, tema)
    return 0 if total == 0 else 1


def main() -> int:
    endereco = sys.argv[1] if len(sys.argv) > 1 else PADRAO

    try:
        return asyncio.run(auditar_os_dois_temas(endereco))
    except Exception as erro:
        print()
        print(f"  Nao consegui auditar {endereco}: {erro}")
        print("  O site esta rodando? Suba com scripts\\rodar_local.ps1")
        print()
        return 2


if __name__ == "__main__":
    sys.exit(main())
