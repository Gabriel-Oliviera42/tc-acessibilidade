import { useEffect, useRef } from 'react'
import useMovimentoReduzido from '../useMovimentoReduzido'

// Quanto a pupila anda, em unidades do desenho (o `viewBox` tem 32).
// O olho tem raio 4,2 e a pupila 1,95: 1,9 é quase o limite antes de a pupila
// encostar na borda branca.
const DESLOCAMENTO = 1.9

// Abaixo desta distância o puxão vai diminuindo até zero. Sem isso, a pupila
// trepida quando o ponteiro passa exatamente por cima do olho: a direção
// inverte a cada pixel.
const ZONA_MORTA = 70

/**
 * O rosto do assistente, desenhado dentro do botão do chat.
 *
 * POR QUE DESENHADO, E NÃO UMA ANIMAÇÃO PRONTA
 * --------------------------------------------
 * Existe acervo de sobra para isso -- LottieFiles é o maior. O problema é o
 * preço: para tocar um arquivo do Lottie o site precisa carregar junto o
 * programa que sabe lê-lo, e ele sozinho pesa cerca de 60 KB compactados. O
 * AcessiLab inteiro pesa 147 KB, depois de uma etapa gasta em cortá-lo de 353
 * para 147. Seria desfazer quase metade daquele trabalho por um enfeite.
 *
 * Aqui o rosto são onze formas de SVG e o movimento é CSS, que já vai no site
 * de qualquer jeito. Custo somado: zero.
 *
 * AS QUATRO CARAS
 * ---------------
 *   parado    | chat fechado. Respira, pisca e segue o ponteiro.
 *   feliz     | ao passar o mouse e no instante em que o chat abre.
 *   pensando  | enquanto a IA monta a resposta.
 *   tchau     | no clique que fecha.
 *
 * Cada cara acende um conjunto de peças e apaga os outros, por CSS. Trocar a
 * expressão é trocar um atributo -- nada é redesenhado.
 *
 * O SVG é decorativo: quem dá o nome do botão é o `aria-label` de quem usa
 * este componente. Por isso `aria-hidden`.
 */
export default function AssistenteRosto({ estado = 'parado', seguirPonteiro = false }) {
  const svgRef = useRef(null)
  const movimentoReduzido = useMovimentoReduzido()

  // Só faz sentido acompanhar o ponteiro nas caras de olho aberto, e nunca
  // contra a vontade de quem pediu menos movimento.
  const seguindo = seguirPonteiro && !movimentoReduzido && estado === 'parado'

  useEffect(() => {
    const svg = svgRef.current
    if (!svg) return undefined

    const pupilas = svg.querySelectorAll('[data-pupila]')

    if (!seguindo) {
      pupilas.forEach((pupila) => { pupila.style.transform = '' })
      return undefined
    }

    let ponteiro = null

    // O número do quadro agendado, para poder cancelá-lo.
    //
    // Sem guardar isto havia um defeito difícil de ver: ao abrir o chat, a
    // limpeza tirava os ouvintes e zerava as pupilas, mas um quadro já
    // agendado ainda disparava logo depois e escrevia a posição de volta. A
    // pupila ficava com um valor velho grudado, que nenhum movimento
    // posterior corrigia -- inclusive depois de a pessoa pedir menos
    // movimento, que era o pior caso.
    //
    // Só aparecia quando o clique vinha no mesmo instante do movimento do
    // ponteiro; testando à mão, com a pausa natural entre mexer o mouse e
    // clicar, nunca acontecia.
    let quadro = 0

    const mirar = () => {
      quadro = 0
      if (!ponteiro) return

      pupilas.forEach((pupila) => {
        const caixa = pupila.getBoundingClientRect()
        if (!caixa.width) return

        const dx = ponteiro.x - (caixa.left + caixa.width / 2)
        const dy = ponteiro.y - (caixa.top + caixa.height / 2)
        const distancia = Math.sqrt(dx * dx + dy * dy) || 1
        const forca = Math.min(1, distancia / ZONA_MORTA)
        const k = (DESLOCAMENTO * forca) / distancia

        // `px` dentro de um transform de elemento SVG vale em unidades do
        // desenho, não em pixels de tela -- então o deslocamento acompanha a
        // escala do ícone sozinho.
        pupila.style.transform = `translate(${(dx * k).toFixed(2)}px, ${(dy * k).toFixed(2)}px)`
      })
    }

    const agendar = () => {
      if (quadro) return
      quadro = window.requestAnimationFrame(mirar)
    }

    const aoMover = (evento) => {
      ponteiro = { x: evento.clientX, y: evento.clientY }
      agendar()
    }

    // Rolar a página move o rosto por baixo de um ponteiro parado.
    window.addEventListener('mousemove', aoMover, { passive: true })
    window.addEventListener('scroll', agendar, { passive: true })

    return () => {
      window.removeEventListener('mousemove', aoMover)
      window.removeEventListener('scroll', agendar)
      // Cancelar ANTES de zerar: o contrário deixaria o quadro pendente
      // escrever por cima do zero.
      if (quadro) window.cancelAnimationFrame(quadro)
      pupilas.forEach((pupila) => { pupila.style.transform = '' })
    }
  }, [seguindo])

  return (
    <svg
      ref={svgRef}
      className="rosto h-[30px] w-[30px] overflow-visible"
      data-estado={estado}
      viewBox="0 0 32 32"
      aria-hidden="true"
      focusable="false"
    >
      {/* Bochechas: só aparecem quando ele fica contente. */}
      <ellipse className="rosto-bochecha" cx="6.6" cy="18.4" rx="2.5" ry="1.7" fill="#fff" />
      <ellipse className="rosto-bochecha" cx="25.4" cy="18.4" rx="2.5" ry="1.7" fill="#fff" />

      {/* Sobrancelhas: dois traços, no mesmo estilo dos ícones do site. */}
      <path
        className="rosto-sobrancelha"
        d="M6.4 7.6 Q10.3 5.6 14 7.2"
        fill="none" stroke="#fff" strokeWidth="1.7" strokeLinecap="round"
      />
      <path
        className="rosto-sobrancelha"
        d="M18 7.2 Q21.7 5.6 25.6 7.6"
        fill="none" stroke="#fff" strokeWidth="1.7" strokeLinecap="round"
      />

      <g className="rosto-olhos-abertos">
        <g className="rosto-olho">
          <circle cx="10.2" cy="13.6" r="4.2" fill="#fff" />
          <circle data-pupila cx="10.2" cy="13.6" r="1.95" fill="#1d4ed8" />
        </g>
        <g className="rosto-olho">
          <circle cx="21.8" cy="13.6" r="4.2" fill="#fff" />
          <circle data-pupila cx="21.8" cy="13.6" r="1.95" fill="#1d4ed8" />
        </g>
      </g>

      <g className="rosto-olhos-felizes">
        <path d="M6.9 14.8 Q10.2 10.2 13.5 14.8" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
        <path d="M18.5 14.8 Q21.8 10.2 25.1 14.8" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
      </g>

      <g className="rosto-olhos-fechados">
        <path d="M7 13.8 H13.4" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
        <path d="M18.6 13.8 H25" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
      </g>

      <path
        className="rosto-boca-normal"
        d="M11.4 20.8 Q16 24.6 20.6 20.8"
        fill="none" stroke="#fff" strokeWidth="1.9" strokeLinecap="round"
      />
      <path className="rosto-boca-aberta" d="M10.6 20 Q16 26.6 21.4 20 Z" fill="#fff" />
      <circle className="rosto-boca-o" cx="16" cy="21.6" r="2.3" fill="#fff" />
      <path
        className="rosto-boca-linha"
        d="M12.6 21.6 H19.4"
        fill="none" stroke="#fff" strokeWidth="1.9" strokeLinecap="round"
      />
    </svg>
  )
}
