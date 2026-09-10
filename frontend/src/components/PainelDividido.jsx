import { useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'

// Onde cada lado para de encolher.
const MINIMO = 300

// Continuar puxando abaixo disto fecha o lado, ainda com o dedo no botão.
//
// A primeira versão usava 150px, e o efeito foi ruim de usar: o painel travava
// no mínimo (300px) e nada mais acontecia por 150px de arrasto, o que parecia
// que fechar só era possível clicando na aba. Agora a distância entre "travou"
// e "fechou" é curta o bastante para a intenção ser óbvia, e a barra fica
// vermelha o caminho inteiro avisando o que vai acontecer.
const FECHAR_EM = MINIMO - 60

// Quanto tempo o painel leva para abrir ou fechar. O conteúdo do lado que
// fecha só some do alcance do teclado depois disso, senão ele desapareceria
// antes da animação terminar.
const ANIMACAO_MS = 220

const LARGURA_PADRAO = 420
const CHAVE = 'acessilab:divisao-do-relatorio'

/**
 * Divide a tela entre o relatório (esquerda) e o site analisado (direita).
 *
 * COMO SE COMPORTA
 * ----------------
 * - A barra do meio arrasta com o mouse e com as setas do teclado.
 * - Cada lado segura em 300px; passar disso fecha o lado, e a barra avisa
 *   antes de soltar.
 * - Um lado fechado volta pela aba que aparece na borda.
 * - A divisão escolhida é lembrada entre visitas.
 *
 * POR QUE COMEÇA COM O RELATÓRIO INTEIRO
 * --------------------------------------
 * A captura da página pesa. Abrindo com o painel do site fechado, ela termina
 * de baixar enquanto a pessoa lê a lista de problemas -- e quando ela abre, já
 * está pronta. O conteúdo do lado fechado continua no documento (largura zero)
 * justamente para isso; `inert` o tira da navegação por teclado enquanto está
 * invisível.
 *
 * A DIVISÃO É O ZOOM
 * ------------------
 * Não há botão de zoom. A foto sempre ocupa a largura disponível, então mover
 * a barra muda o tamanho dela: fechar o relatório dá a tela inteira ao site e
 * a foto chega ao tamanho real sozinha.
 */
export default function PainelDividido({
  rotuloEsquerda,
  rotuloDireita,
  cabecalhoEsquerda,
  cabecalhoDireita,
  children,
}) {
  const [esquerda, direita] = children

  const [estado, setEstado] = useState(() => {
    try {
      const salvo = JSON.parse(window.localStorage.getItem(CHAVE) || 'null')
      if (salvo && typeof salvo.largura === 'number') {
        return {
          largura: salvo.largura,
          fechado: salvo.fechado === 'esq' || salvo.fechado === 'dir' ? salvo.fechado : 'dir',
        }
      }
    } catch {
      // Armazenamento bloqueado: usa o padrão.
    }
    return { largura: LARGURA_PADRAO, fechado: 'dir' }
  })

  const [vaiFechar, setVaiFechar] = useState(false)

  // Arrastando: durante o arrasto a largura acompanha o ponteiro sem
  // transição, senão o painel ficaria sempre 200ms atrás da mão.
  const [arrastando, setArrastando] = useState(false)


  // A largura total precisa ser estado, e nao leitura de ref na renderizacao:
  // o `aria-valuemax` da barra depende dela, e ler ref durante a renderizacao
  // faz o valor ficar velho sem o React perceber.
  const [larguraTotal, setLarguraTotal] = useState(0)

  const areaRef = useRef(null)
  const divisorRef = useRef(null)
  const arrastandoRef = useRef(false)

  useEffect(() => {
    try {
      window.localStorage.setItem(CHAVE, JSON.stringify(estado))
    } catch {
      // Sem armazenamento: a divisão vale só nesta visita.
    }
  }, [estado])

  /**
   * Quem termina o arrasto quando a barra some no meio dele.
   *
   * Fechar um lado arrastando desmonta a própria barra -- e com ela vai embora
   * o `onPointerUp` que encerraria o arrasto. O efeito era invisível na hora e
   * estragava a página inteira depois: o cursor continuava de redimensionar,
   * nenhum texto podia ser selecionado, e as animações do painel ficavam
   * desligadas, porque para o componente o dedo nunca tinha saído do botão.
   *
   * Ouvir no `window` resolve pelos dois lados: funciona com a barra montada e
   * continua funcionando depois que ela deixa de existir.
   */
  const encerrarArrasto = () => {
    if (!arrastandoRef.current) return
    arrastandoRef.current = false
    setArrastando(false)
    setVaiFechar(false)
    document.body.classList.remove('select-none', 'cursor-col-resize')
  }

  useEffect(() => {
    if (!arrastando) return undefined

    const soltar = () => encerrarArrasto()

    window.addEventListener('pointerup', soltar)
    window.addEventListener('pointercancel', soltar)

    return () => {
      window.removeEventListener('pointerup', soltar)
      window.removeEventListener('pointercancel', soltar)
    }
  }, [arrastando])

  useEffect(() => {
    const area = areaRef.current
    if (!area) return

    const medir = () => setLarguraTotal(area.clientWidth)
    medir()

    const observador = new ResizeObserver(medir)
    observador.observe(area)
    return () => observador.disconnect()
  }, [])

  // Largura util: o total menos a barra do meio.
  const espacoTotal = () => Math.max((areaRef.current?.clientWidth || larguraTotal) - 10, 0)

  const definirPorPosicao = (x) => {
    const total = espacoTotal()
    if (total <= 0) return

    if (x < FECHAR_EM) {
      setEstado((a) => ({ ...a, fechado: 'esq' }))
    } else if (total - x < FECHAR_EM) {
      setEstado((a) => ({ ...a, fechado: 'dir' }))
    } else {
      setEstado({
        fechado: null,
        largura: Math.max(MINIMO, Math.min(x, total - MINIMO)),
      })
    }
  }

  /**
   * Põe o painel no alto da tela.
   *
   * Sem isto, quem estava no fim do relatório e abria a foto continuava no fim
   * do relatório: a foto abria acima da linha de visão, e era preciso rolar
   * para trás para achá-la. Não é navegação -- a página é a mesma, só a
   * posição de leitura muda.
   */
  const trazerParaVista = () => {
    const area = areaRef.current
    if (!area) return

    const suave = !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

    window.scrollTo({
      top: Math.max(area.getBoundingClientRect().top + window.scrollY - 12, 0),
      behavior: suave ? 'smooth' : 'auto',
    })
  }

  const abrir = () => {
    setEstado((a) => {
      const total = espacoTotal()
      const cabe = total > 2 * MINIMO
        ? Math.max(MINIMO, Math.min(a.largura, total - MINIMO))
        : Math.round(total / 2)
      return { fechado: null, largura: cabe }
    })
    trazerParaVista()
  }

  // ---- arrastar ----
  const aoApontar = (evento) => {
    arrastandoRef.current = true
    setArrastando(true)
    divisorRef.current?.setPointerCapture(evento.pointerId)
    document.body.classList.add('select-none', 'cursor-col-resize')
  }

  const aoMover = (evento) => {
    if (!arrastandoRef.current) return

    const caixa = areaRef.current?.getBoundingClientRect()
    if (!caixa) return

    const x = evento.clientX - caixa.left
    const total = espacoTotal()

    // O aviso vermelho aparece assim que o painel trava no mínimo, e não só
    // na hora de fechar: é o trecho em que a largura para de responder, e sem
    // sinal nenhum parece que a barra travou de vez.
    setVaiFechar(x < MINIMO || total - x < MINIMO)
    definirPorPosicao(x)
  }

  const aoSoltar = (evento) => {
    divisorRef.current?.releasePointerCapture?.(evento.pointerId)
    encerrarArrasto()
  }

  const aoTeclar = (evento) => {
    const passo = evento.shiftKey ? 96 : 24
    const atual = estado.fechado === 'esq' ? 0
      : estado.fechado === 'dir' ? espacoTotal()
        : estado.largura

    if (evento.key === 'ArrowLeft') {
      evento.preventDefault()
      definirPorPosicao(atual - passo)
    } else if (evento.key === 'ArrowRight') {
      evento.preventDefault()
      definirPorPosicao(atual + passo)
    } else if (evento.key === 'Home') {
      evento.preventDefault()
      setEstado((a) => ({ ...a, fechado: 'esq' }))
    } else if (evento.key === 'End') {
      evento.preventDefault()
      setEstado((a) => ({ ...a, fechado: 'dir' }))
    }
  }

  const esqFechada = estado.fechado === 'esq'
  const dirFechada = estado.fechado === 'dir'

  /**
   * A transição de um dos lados.
   *
   * O truque está no `visibility`. Um painel fechado precisa sumir de verdade
   * -- senão dá para chegar nele pelo teclado e o leitor de tela lê conteúdo
   * que não está na tela --, mas se ele sumisse na hora, a animação de fechar
   * não teria o que mostrar.
   *
   * Então: ao FECHAR, o `visibility: hidden` é adiado pelo tempo exato da
   * animação (`visibility 0s linear 220ms`), e o conteúdo fica visível
   * encolhendo até o fim. Ao ABRIR, o atraso é zero e ele reaparece
   * imediatamente, junto com a largura.
   *
   * Isto poderia ser um `setTimeout` guardando um estado, e foi assim na
   * primeira tentativa -- mas mudar estado dentro de um efeito provoca
   * renderizações em cascata, e o próprio lint do React reclama. O CSS já
   * sabe adiar; era só pedir.
   */
  const animar = (fechada) => (arrastando
    ? undefined
    : `flex-basis ${ANIMACAO_MS}ms ease, flex-grow ${ANIMACAO_MS}ms ease, `
      + `visibility 0s linear ${fechada ? ANIMACAO_MS : 0}ms`)

  const aba = (lado, rotulo) => (
    <button
      type="button"
      onClick={abrir}
      className={`hidden w-10 shrink-0 items-center justify-center gap-2 border border-slate-200 bg-white text-slate-600 transition hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue-600 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100 lg:flex ${
        lado === 'esq'
          ? 'rounded-l-lg border-r-0'
          : 'rounded-r-lg border-l-0'
      }`}
    >
      {lado === 'esq'
        ? <ChevronRight size={16} aria-hidden="true" className="text-blue-700 dark:text-blue-400" />
        : <ChevronLeft size={16} aria-hidden="true" className="text-blue-700 dark:text-blue-400" />}
      <span className="text-sm font-medium [writing-mode:vertical-rl]">{rotulo}</span>
    </button>
  )

  return (
    <div
      ref={areaRef}
      // Abaixo de lg a divisão não faz sentido: os dois viram um embaixo do
      // outro, cada um com altura própria.
      className="mt-5 flex flex-col gap-5 lg:h-[calc(100vh-6rem)] lg:min-h-[32rem] lg:flex-row lg:items-stretch lg:gap-0"
    >
      {esqFechada && aba('esq', rotuloEsquerda)}

      <section
        aria-label={rotuloEsquerda}
        // `inert` tira o conteúdo invisível da navegação por teclado; sem ele,
        // dava para tabular para dentro de um painel fechado.
        inert={esqFechada || undefined}
        style={{
          transition: animar(esqFechada),
          visibility: esqFechada ? 'hidden' : undefined,
          flexBasis: esqFechada || dirFechada ? 0 : `${estado.largura}px`,
          flexGrow: dirFechada ? 1 : 0,
          // Fixo só quando os dois lados estão abertos: aí a largura é a que a
          // barra definiu. Sozinho na tela, precisa poder encolher, senão
          // cresce até a largura do conteúdo e estoura a janela.
          flexShrink: esqFechada || dirFechada ? 1 : 0,
        }}
        className={`flex min-w-0 flex-col overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-900 lg:rounded-r-none ${
          esqFechada ? 'border-0 p-0' : ''
        } ${dirFechada ? 'lg:rounded-r-lg' : 'lg:border-r-0'}`}
      >
        {cabecalhoEsquerda}
        <div className="min-h-0 flex-1 overflow-y-auto">{esquerda}</div>
      </section>

      {!estado.fechado && (
        <div
          ref={divisorRef}
          role="separator"
          aria-orientation="vertical"
          aria-label="Ajustar a divisão entre o relatório e o site"
          aria-valuenow={Math.round(estado.largura)}
          aria-valuemin={MINIMO}
          aria-valuemax={Math.max(larguraTotal - 10 - MINIMO, MINIMO)}
          tabIndex={0}
          onPointerDown={aoApontar}
          onPointerMove={aoMover}
          onPointerUp={aoSoltar}
          onPointerCancel={aoSoltar}
          onKeyDown={aoTeclar}
          className="hidden w-2.5 shrink-0 cursor-col-resize touch-none items-center justify-center border-y border-slate-200 bg-slate-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue-600 dark:border-slate-700 dark:bg-slate-800 lg:flex"
        >
          <span
            aria-hidden="true"
            className={`w-0.5 rounded-full transition-all ${
              vaiFechar
                ? 'h-14 w-1 bg-red-600 dark:bg-red-400'
                : 'h-8 bg-slate-300 dark:bg-slate-600'
            }`}
          />
        </div>
      )}

      <section
        aria-label={rotuloDireita}
        inert={dirFechada || undefined}
        style={{
          transition: animar(dirFechada),
          visibility: dirFechada ? 'hidden' : undefined,
          flexGrow: dirFechada ? 0 : 1,
          flexBasis: dirFechada ? 0 : 0,
          flexShrink: 1,
        }}
        className={`flex min-w-0 flex-col overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-900 lg:rounded-l-none ${
          dirFechada ? 'border-0 p-0' : ''
        } ${esqFechada ? 'lg:rounded-l-lg' : 'lg:border-l-0'}`}
      >
        {cabecalhoDireita}
        <div className="min-h-0 flex-1 overflow-hidden">{direita}</div>
      </section>

      {dirFechada && aba('dir', rotuloDireita)}
    </div>
  )
}
