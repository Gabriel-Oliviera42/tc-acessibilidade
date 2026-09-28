import { useEffect, useState } from 'react'
import useMovimentoReduzido from '../useMovimentoReduzido'

// Tempo total da animação: o giro do pingo (1s) mais o atraso da última letra
// do "Lab" (0,6s) com a sua meia-segundo. Depois disso a classe sai.
const DURACAO_MS = 1150

/**
 * A marca do AcessiLab, escrita em texto, com o pingo do "i" animado.
 *
 * O PINGO É UM ELEMENTO À PARTE
 * -----------------------------
 * Na fonte, o pingo faz parte da letra "i" -- não há como animar só ele. A
 * saída é escrever a letra sem pingo (o "ı" do alfabeto turco, U+0131, que
 * existe nas fontes do sistema) e desenhar o losango por cima, como um
 * elemento próprio. Aí ele gira sozinho.
 *
 * O `aria-label` do botão diz "AcessiLab", porque o "ı" sem ponto seria lido
 * errado por um leitor de tela, e as letras separadas em `<span>` seriam
 * soletradas.
 *
 * A ANIMAÇÃO
 * ----------
 * Ao clicar: o losango dá uma volta e, quando está terminando, as três letras
 * azuis acendem uma depois da outra. As duas coisas em sequência, e não ao
 * mesmo tempo -- juntas elas disputam a atenção e não se vê bem nenhuma das
 * duas. Assim o olho vai primeiro ao pingo e é levado para o nome.
 *
 * Não anima sozinha em momento nenhum: só quando alguém clica.
 *
 * NUNCA QUEBRA EM DUAS LINHAS
 * ---------------------------
 * `whitespace-nowrap` nao e enfeite. Num celular de 390px o cabecalho ficava
 * apertado e o nome quebrava no meio -- "AcessiLa" numa linha e "b" na outra,
 * com o losango solto. Uma marca partida ao meio parece defeito do site.
 *
 * SOBRE A FONTE
 * -------------
 * Usa a fonte do próprio site, sem baixar nenhuma outra. Uma fonte de marca
 * custaria um download a mais e, pior, uma dependência de servidor externo --
 * arriscado justamente na rede da faculdade, onde o site já tem problema. Se
 * houver o arquivo da marca em SVG, é só trocar o conteúdo deste componente:
 * a animação continua valendo, mirando as mesmas classes.
 */
export default function Marca({ className = '' }) {
  const [animando, setAnimando] = useState(false)
  const movimentoReduzido = useMovimentoReduzido()

  useEffect(() => {
    if (!animando) return undefined
    const relogio = setTimeout(() => setAnimando(false), DURACAO_MS)
    return () => clearTimeout(relogio)
  }, [animando])

  const tocar = () => {
    if (movimentoReduzido) return
    // Reiniciar não é preciso: a classe só volta depois de a anterior acabar.
    if (!animando) setAnimando(true)
  }

  return (
    <button
      type="button"
      onClick={tocar}
      aria-label="AcessiLab"
      title="AcessiLab"
      className={`marca group whitespace-nowrap rounded-md text-xl font-bold leading-none tracking-tight text-slate-950 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:ring-offset-2 dark:text-slate-50 dark:focus-visible:ring-offset-slate-900 ${
        animando ? 'marca-tocando' : ''
      } ${className}`}
    >
      <span aria-hidden="true">
        Acess
        <span className="marca-i">
          &#x131;
          <span className="marca-pingo" />
        </span>
        <span className="marca-lab text-blue-700 dark:text-blue-400">
          <span>L</span><span>a</span><span>b</span>
        </span>
      </span>
    </button>
  )
}
