import { useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'

// Onde cada lado para de encolher.
const MINIMO = 300

// Continuar puxando abaixo disto fecha o lado. Fica bem distante do mínimo de
// propósito: é preciso insistir para fechar, então ninguém fecha sem querer só
// por arrastar rápido demais.
const FECHAR_EM = 150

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

  const abrir = () => {
    setEstado((a) => {
      const total = espacoTotal()
      const cabe = total > 2 * MINIMO
        ? Math.max(MINIMO, Math.min(a.largura, total - MINIMO))
        : Math.round(total / 2)
      return { fechado: null, largura: cabe }
    })
  }

  // ---- arrastar ----
  const aoApontar = (evento) => {
    arrastandoRef.current = true
    divisorRef.current?.setPointerCapture(evento.pointerId)
    document.body.classList.add('select-none', 'cursor-col-resize')
  }

  const aoMover = (evento) => {
    if (!arrastandoRef.current) return

    const caixa = areaRef.current?.getBoundingClientRect()
    if (!caixa) return

    const x = evento.clientX - caixa.left
    const total = espacoTotal()

    setVaiFechar(x < FECHAR_EM || total - x < FECHAR_EM)
    definirPorPosicao(x)
  }

  const aoSoltar = (evento) => {
    if (!arrastandoRef.current) return
    arrastandoRef.current = false
    divisorRef.current?.releasePointerCapture?.(evento.pointerId)
    setVaiFechar(false)
    document.body.classList.remove('select-none', 'cursor-col-resize')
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
      className="mt-5 flex flex-col gap-5 lg:h-[calc(100vh-15rem)] lg:min-h-[32rem] lg:flex-row lg:items-stretch lg:gap-0"
    >
      {esqFechada && aba('esq', rotuloEsquerda)}

      <section
        aria-label={rotuloEsquerda}
        // `inert` tira o conteúdo invisível da navegação por teclado; sem ele,
        // dava para tabular para dentro de um painel fechado.
        inert={esqFechada || undefined}
        style={{
          flexBasis: esqFechada || dirFechada ? 0 : `${estado.largura}px`,
          flexGrow: dirFechada ? 1 : 0,
          // Fixo só quando os dois lados estão abertos: aí a largura é a que a
          // barra definiu. Sozinho na tela, precisa poder encolher, senão
          // cresce até a largura do conteúdo e estoura a janela.
          flexShrink: esqFechada || dirFechada ? 1 : 0,
        }}
        className={`flex min-w-0 flex-col overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-900 lg:rounded-r-none ${
          esqFechada ? 'invisible w-0 border-0 p-0 lg:basis-0' : ''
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
          flexGrow: dirFechada ? 0 : 1,
          flexBasis: dirFechada ? 0 : 0,
          flexShrink: 1,
        }}
        className={`flex min-w-0 flex-col overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-900 lg:rounded-l-none ${
          dirFechada ? 'invisible w-0 border-0 p-0' : ''
        } ${esqFechada ? 'lg:rounded-l-lg' : 'lg:border-l-0'}`}
      >
        {cabecalhoDireita}
        <div className="min-h-0 flex-1 overflow-hidden">{direita}</div>
      </section>

      {dirFechada && aba('dir', rotuloDireita)}
    </div>
  )
}
