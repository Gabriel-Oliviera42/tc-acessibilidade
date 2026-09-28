import { useEffect, useState } from 'react'

const CONSULTA = '(prefers-reduced-motion: reduce)'

/**
 * Diz se a pessoa pediu ao sistema para reduzir animações.
 *
 * POR QUE ISTO EXISTE
 * -------------------
 * Movimento na tela não é neutro: há quem sinta enjoo, tontura ou enxaqueca
 * com isso. Todo sistema operacional tem um ajuste de "reduzir movimento", e
 * o navegador conta ao site quando ele está ligado.
 *
 * O CSS já respeita esse ajuste sozinho, com `@media (prefers-reduced-motion:
 * reduce)` -- e é assim que as animações do AcessiLab param. Mas há movimento
 * que o CSS não controla: as pupilas do assistente seguem o ponteiro por
 * JavaScript, e nenhuma regra de CSS desliga isso. Daí este gancho.
 *
 * Numa ferramenta de acessibilidade, deixar passar seria constrangedor.
 *
 * O valor é lido de novo se a pessoa mudar o ajuste com o site aberto, sem
 * precisar recarregar.
 */
export default function useMovimentoReduzido() {
  const [reduzido, setReduzido] = useState(() => {
    try {
      return window.matchMedia(CONSULTA).matches
    } catch {
      // Navegador antigo, ou ambiente de teste sem matchMedia: assume que
      // pode animar. Errar para o lado do movimento é o comportamento de
      // sempre da web, e não quebra nada.
      return false
    }
  })

  useEffect(() => {
    let consulta
    try {
      consulta = window.matchMedia(CONSULTA)
    } catch {
      return undefined
    }

    const aoMudar = (evento) => setReduzido(evento.matches)

    // Safari antigo só tem addListener, que é obsoleto nos outros.
    if (consulta.addEventListener) consulta.addEventListener('change', aoMudar)
    else consulta.addListener(aoMudar)

    return () => {
      if (consulta.removeEventListener) consulta.removeEventListener('change', aoMudar)
      else consulta.removeListener(aoMudar)
    }
  }, [])

  return reduzido
}
