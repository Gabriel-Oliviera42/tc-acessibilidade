"""
Confere, pela interface de verdade, se o site aguenta os casos ruins de uso.

DE ONDE VEM ESTA LISTA
----------------------
Do proprio AGENTS.md, secao "Qualidade Esperada", escrita pelo dono do projeto:

    O projeto deve ficar simples de explicar em banca, facil de demonstrar e
    resistente a erros comuns de usuario, como:
      - URL sem http:// ou https://
      - site fora do ar
      - site lento
      - site pesado demais para o servidor
      - timeout na analise
      - erro de rede
      - fila com outras analises na frente
      - IA indisponivel ou sem chave configurada

    Mensagens para usuario devem ser simples, profissionais e amigaveis.
    Detalhes tecnicos devem aparecer nos logs ou em areas especificas de debug,
    nao como resposta bruta para usuario comum.

Este script pega cada item que da para verificar sem o servidor da faculdade e
confere tres coisas, atraves do navegador, como um usuario faria:

  1. apareceu alguma mensagem na tela (e nao tela branca ou bolinha eterna);
  2. a mensagem nao usa jargao tecnico;
  3. a interface nao ficou travada -- da para tentar de novo.

USO
    Com o site rodando (scripts\\rodar_local.ps1):

    cd backend
    .venv\\Scripts\\python.exe ..\\scripts\\conferir_casos_dificeis.py
"""

import asyncio
import sys

from playwright.async_api import async_playwright


PADRAO = "http://127.0.0.1:5173/"

VERDE = "\033[92m"
VERMELHO = "\033[91m"
AMARELO = "\033[93m"
CINZA = "\033[90m"
RESET = "\033[0m"

# Termos que nao podem chegar ao usuario comum. Se um destes aparecer na tela,
# a mensagem falhou -- por mais correta que esteja tecnicamente.
JARGAO = [
    "traceback", "exception", "stack", "playwright", "chromium", "celery",
    "redis", "mongodb", "pymongo", "axecore", "asyncio", "none", "null",
    "undefined", "500", "internal server error", "err_", "econn",
]


class Caso:
    def __init__(self, nome, url, espera_analise=False, deve_dar_certo=False):
        self.nome = nome
        self.url = url
        # Casos recusados na validacao respondem na hora; os que abrem o
        # navegador demoram.
        self.espera_analise = espera_analise
        self.deve_dar_certo = deve_dar_certo


CASOS = [
    Caso("campo vazio", ""),
    # Sem "https://" na frente: o site tem que completar sozinho.
    # Usa wikipedia.org e nao example.com porque o DNS de algumas redes
    # domesticas nao resolve os dominios de exemplo -- e ai o teste falharia
    # por causa da rede, nao do codigo.
    Caso("URL sem http:// (o site deve completar)", "pt.wikipedia.org/wiki/Acessibilidade",
         espera_analise=True, deve_dar_certo=True),
    Caso("URL incompleta", "https://"),
    Caso("esquema que nao e site", "file:///etc/passwd"),
    Caso("endereco de rede interna", "http://192.168.0.1/", espera_analise=True),
    Caso("porta que nao e de site", "http://example.com:22/", espera_analise=True),
    Caso("site que nao existe", "https://site-que-nao-existe-987654321.com",
         espera_analise=True),
]


async def texto_visivel(pagina) -> str:
    """Junta o texto de tudo que a pagina esta anunciando ao usuario."""
    return await pagina.evaluate(
        """() => {
            const partes = [];
            document.querySelectorAll('[aria-live], [role="alert"]').forEach(e => {
                if (e.innerText && e.innerText.trim()) partes.push(e.innerText.trim());
            });
            return partes.join(' | ');
        }"""
    )


async def rodar_caso(pagina, endereco, caso) -> dict:
    await pagina.goto(endereco, wait_until="load", timeout=30000)
    await pagina.wait_for_timeout(900)

    if caso.url:
        await pagina.fill('input[type="text"]', caso.url)

    await pagina.click('button[type="submit"]')

    # Espera o FIM de verdade antes de ler a mensagem.
    #
    # Ler cedo demais captura o texto de passagem ("Analise recebida e colocada
    # na fila") em vez da resposta final -- foi o que aconteceu na primeira
    # versao deste script, e dava a impressao de que o site tinha respondido
    # errado quando na verdade ele ainda estava trabalhando.
    limite = 150 if caso.espera_analise else 12
    mensagem = ""
    deu_resultado = False

    for _ in range(limite):
        await pagina.wait_for_timeout(1000)

        estado = await pagina.evaluate(
            """() => {
                const b = document.querySelector('button[type="submit"]');
                return {
                    carregando: !!b && b.disabled,
                    temResultado: !!document.querySelector('article') ||
                                  !!document.querySelector('[class*="emerald"]'),
                };
            }"""
        )

        if not estado["carregando"]:
            # Terminou. Um instante para a tela assentar antes de ler.
            await pagina.wait_for_timeout(400)
            deu_resultado = estado["temResultado"] or await pagina.evaluate(
                """() => !!document.querySelector('article') ||
                         !!document.querySelector('[class*="emerald"]')"""
            )
            mensagem = await texto_visivel(pagina)
            break

    travado = not mensagem and not deu_resultado

    # Da para tentar de novo?
    pode_tentar = await pagina.evaluate(
        """() => {
            const b = document.querySelector('button[type="submit"]');
            const i = document.querySelector('input[type="text"]');
            return !!b && !b.disabled && !!i && !i.disabled;
        }"""
    )

    achados = [j for j in JARGAO if j in mensagem.lower()]

    # O limitador de uso e por IP e vale para o script inteiro. Se ele disparar
    # no meio, os casos seguintes recebem a mensagem de limite em vez do que
    # deveriam testar -- e a mensagem de limite e amigavel, entao passariam.
    #
    # Um teste que passa sem ter testado nada e pior do que um teste que falha:
    # ele esconde o problema. Por isso isto e detectado e reportado a parte.
    bateu_no_limite = "demais em pouco tempo" in mensagem.lower()

    return {
        "mensagem": mensagem,
        "deu_resultado": deu_resultado,
        "travado": travado,
        "pode_tentar": pode_tentar,
        "jargao": achados,
        "bateu_no_limite": bateu_no_limite,
    }


async def conferir(endereco: str) -> int:
    falhas = 0
    nao_testados = []

    print()
    print("=" * 76)
    print("  CASOS RUINS DE USO  --  lista do AGENTS.md, conferida pela interface")
    print("=" * 76)

    async with async_playwright() as p:
        navegador = await p.chromium.launch()

        try:
            pagina = await navegador.new_page(viewport={"width": 1400, "height": 900})

            for caso in CASOS:
                r = await rodar_caso(pagina, endereco, caso)

                if r["bateu_no_limite"]:
                    nao_testados.append(caso.nome)
                    print()
                    print(f"  {AMARELO}[NAO TESTADO]{RESET} {caso.nome}")
                    print(f"        {CINZA}-> o limite de uso disparou antes deste caso{RESET}")
                    continue

                problemas = []

                if caso.deve_dar_certo:
                    if not r["deu_resultado"]:
                        problemas.append("deveria ter concluido a analise e nao concluiu")
                else:
                    if r["travado"]:
                        problemas.append("nao mostrou mensagem nenhuma (tela muda)")
                    if r["deu_resultado"]:
                        problemas.append("deveria ter sido recusado e passou")

                if r["jargao"]:
                    problemas.append(f"jargao na tela: {', '.join(r['jargao'])}")

                if not r["pode_tentar"]:
                    problemas.append("a interface ficou travada; nao da para tentar de novo")

                marca = f"{VERDE}[ok]{RESET}" if not problemas else f"{VERMELHO}[FALHOU]{RESET}"
                print()
                print(f"  {marca} {caso.nome}")
                print(f"        entrada: {caso.url or '(vazio)'}")

                if caso.deve_dar_certo and r["deu_resultado"]:
                    print(f"        {CINZA}-> analise concluida, como esperado{RESET}")
                elif r["mensagem"]:
                    texto = r["mensagem"].replace("\n", " ")[:110]
                    print(f"        {CINZA}-> \"{texto}\"{RESET}")

                for p_ in problemas:
                    print(f"        {VERMELHO}-> {p_}{RESET}")
                    falhas += 1

            # ---- IA sem chave -------------------------------------------------
            print()
            print("-" * 76)
            await pagina.goto(endereco, wait_until="load")
            await pagina.wait_for_timeout(900)
            await pagina.click('button[aria-label*="assistente" i]')
            await pagina.wait_for_timeout(700)
            await pagina.fill('input[aria-label*="pergunta" i]', "como corrijo um alt de imagem?")
            await pagina.keyboard.press("Enter")
            await pagina.wait_for_timeout(6000)

            conversa = await pagina.evaluate(
                """() => {
                    const log = document.querySelector('[role="log"]');
                    return log ? log.innerText.trim() : '';
                }"""
            )
            ultima = conversa.split("\n")[-1] if conversa else ""
            achados = [j for j in JARGAO if j in ultima.lower()]

            if not ultima:
                print(f"  {VERMELHO}[FALHOU]{RESET} IA sem chave: o chat nao respondeu nada")
                falhas += 1
            elif achados:
                print(f"  {VERMELHO}[FALHOU]{RESET} IA sem chave: jargao na resposta ({', '.join(achados)})")
                falhas += 1
            else:
                print(f"  {VERDE}[ok]{RESET} IA sem chave configurada")
                print(f"        {CINZA}-> \"{ultima[:100]}\"{RESET}")

        finally:
            await navegador.close()

    print()
    print("=" * 76)
    if falhas == 0 and not nao_testados:
        print(f"  {VERDE}Todos os casos passaram.{RESET}")
    elif falhas == 0:
        print(f"  {AMARELO}Os casos testados passaram, mas {len(nao_testados)} nao chegaram"
              f" a ser testados.{RESET}")
    else:
        print(f"  {VERMELHO}{falhas} problema(s) encontrado(s).{RESET}")

    if nao_testados:
        print()
        print(f"  {AMARELO}Nao testados (o limite de uso disparou):{RESET}")
        for nome in nao_testados:
            print(f"    - {nome}")
        print()
        print(f"  {CINZA}O limite e contado em memoria, por IP. Para zerar, reinicie o")
        print(f"  backend e rode de novo -- ou espere alguns minutos.{RESET}")
    print("=" * 76)
    print()
    print(f"  {AMARELO}So no servidor da faculdade (precisam de fila de verdade):{RESET}")
    print("    - fila com outras analises na frente")
    print("    - site pesado demais para o servidor")
    print("    - timeout de analise em site lento de verdade")
    print()

    return 0 if (falhas == 0 and not nao_testados) else 1


def main() -> int:
    endereco = sys.argv[1] if len(sys.argv) > 1 else PADRAO

    try:
        return asyncio.run(conferir(endereco))
    except Exception as erro:
        print()
        print(f"  Nao consegui conferir {endereco}: {erro}")
        print("  O site esta rodando? Suba com scripts\\rodar_local.ps1")
        print()
        return 2


if __name__ == "__main__":
    sys.exit(main())
