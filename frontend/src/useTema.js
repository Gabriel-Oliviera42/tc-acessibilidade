import { useCallback, useEffect, useState } from 'react'

const CHAVE = 'acessilab:tema'

/**
 * Controla o tema claro/escuro do AcessiLab.
 *
 * Regras, na ordem:
 *   1. se a pessoa ja escolheu alguma vez, vale a escolha dela;
 *   2. senao, vale a preferencia do sistema operacional;
 *   3. se o navegador nao souber dizer, claro.
 *
 * A escolha fica no navegador de quem usa, e nao no servidor: e preferencia
 * pessoal, nao configuracao do sistema.
 */
export function useTema() {
  const [tema, setTema] = useState(() => {
    try {
      const salvo = window.localStorage.getItem(CHAVE)
      if (salvo === 'claro' || salvo === 'escuro') return salvo
    } catch {
      // Navegador com armazenamento bloqueado (aba anonima, por exemplo).
    }

    try {
      return window.matchMedia('(prefers-color-scheme: dark)').matches
        ? 'escuro'
        : 'claro'
    } catch {
      return 'claro'
    }
  })

  // Aplica no <html>, que e onde o Tailwind procura a classe `dark`.
  useEffect(() => {
    const raiz = document.documentElement

    raiz.classList.toggle('dark', tema === 'escuro')

    // Faz o navegador desenhar as partes que sao dele -- barra de rolagem,
    // fundo de campo de formulario -- no tom certo. Sem isto, a barra de
    // rolagem fica branca no meio de uma pagina escura.
    raiz.style.colorScheme = tema === 'escuro' ? 'dark' : 'light'

    try {
      window.localStorage.setItem(CHAVE, tema)
    } catch {
      // Sem armazenamento: o tema vale so nesta visita.
    }
  }, [tema])

  // Se a pessoa NUNCA escolheu, acompanha a mudanca de preferencia do sistema
  // enquanto a aba estiver aberta. Depois de escolher, para de acompanhar --
  // seria estranho o site desfazer a escolha dela sozinho.
  useEffect(() => {
    let jaEscolheu = false

    try {
      jaEscolheu = Boolean(window.localStorage.getItem(CHAVE))
    } catch {
      jaEscolheu = false
    }

    if (jaEscolheu) return

    const consulta = window.matchMedia('(prefers-color-scheme: dark)')
    const aoMudar = (evento) => setTema(evento.matches ? 'escuro' : 'claro')

    consulta.addEventListener('change', aoMudar)
    return () => consulta.removeEventListener('change', aoMudar)
  }, [])

  const alternarTema = useCallback(() => {
    setTema((atual) => (atual === 'escuro' ? 'claro' : 'escuro'))
  }, [])

  return { tema, alternarTema, escuro: tema === 'escuro' }
}
