import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { Bot, Check, Copy, Send, X } from 'lucide-react'
import AssistenteRosto from './AssistenteRosto'
import { PrismLight as SyntaxHighlighter } from 'react-syntax-highlighter'
import { vscDarkPlus } from 'react-syntax-highlighter/dist/esm/styles/prism'
import markup from 'react-syntax-highlighter/dist/esm/languages/prism/markup'
import css from 'react-syntax-highlighter/dist/esm/languages/prism/css'
import javascript from 'react-syntax-highlighter/dist/esm/languages/prism/javascript'
import jsx from 'react-syntax-highlighter/dist/esm/languages/prism/jsx'

// "PrismLight" em vez de "Prism", registrando so o que a IA realmente devolve.
//
// O `Prism` normal empacota TODAS as gramaticas de linguagem que a biblioteca
// conhece -- mais de 200, de Fortran a Zig -- e o AcessiLab so mostra codigo de
// pagina web. Eram centenas de KB baixados por cada visitante para nada.
//
// Se algum dia a IA passar a responder com outra linguagem, e so registrar
// mais uma aqui.
SyntaxHighlighter.registerLanguage('markup', markup)
SyntaxHighlighter.registerLanguage('html', markup)
SyntaxHighlighter.registerLanguage('xml', markup)
SyntaxHighlighter.registerLanguage('css', css)
SyntaxHighlighter.registerLanguage('javascript', javascript)
SyntaxHighlighter.registerLanguage('js', javascript)
SyntaxHighlighter.registerLanguage('jsx', jsx)

const CodeBlock = ({ inline, className, children, ...props }) => {
  const [copiado, setCopiado] = useState(false)
  const match = /language-(\w+)/.exec(className || '')
  const codigoLimpo = String(children).replace(/\n$/, '')

  const copiarParaAreaDeTransferencia = () => {
    navigator.clipboard.writeText(codigoLimpo)
    setCopiado(true)
    setTimeout(() => setCopiado(false), 2000)
  }

  if (!inline && match) {
    return (
      <div className="group relative my-3 overflow-hidden rounded-lg border border-slate-700">
        <button
          type="button"
          onClick={copiarParaAreaDeTransferencia}
          className="absolute right-2 top-2 z-10 inline-flex items-center gap-1 rounded-md bg-slate-700 px-2 py-1 text-xs font-medium text-slate-100 dark:text-slate-100 opacity-0 transition group-hover:opacity-100"
        >
          {copiado ? <Check size={13} aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}
          {copiado ? 'Copiado' : 'Copiar'}
        </button>

        {/*
          tabIndex={0} pelo mesmo motivo do bloco de codigo do relatorio: este
          quadro rola na horizontal quando a linha e longa, e sem ser focavel
          quem navega por teclado nao alcanca o resto do codigo.

          Este passou despercebido na Etapa 6 porque a auditoria abria o chat
          sem chave de IA -- nunca havia codigo dentro para rolar. A auditoria
          agora finge uma resposta com codigo, justamente para nao repetir isso.
        */}
        <SyntaxHighlighter
          style={vscDarkPlus}
          language={match[1]}
          PreTag="div"
          tabIndex={0}
          role="group"
          aria-label={`Exemplo de codigo em ${match[1]}`}
          customStyle={{ margin: 0, padding: '1.5rem 1rem 1rem 1rem', fontSize: '0.85rem' }}
          {...props}
        >
          {codigoLimpo}
        </SyntaxHighlighter>
      </div>
    )
  }

  return (
    <code className="rounded bg-slate-200 dark:bg-slate-700 px-1.5 py-0.5 font-mono text-[0.8em] text-slate-800 dark:text-slate-200" {...props}>
      {children}
    </code>
  )
}

export default function ChatWidget({
  chatAberto,
  setChatAberto,
  mensagens,
  inputChat,
  setInputChat,
  enviarMensagemIA,
  chatCarregando,
  chatFimRef,
}) {
  const campoRef = useRef(null)
  const botaoAbrirRef = useRef(null)
  const jaMontou = useRef(false)

  // A cara que o assistente faz por um instante, depois de um clique. Volta
  // sozinha ao normal -- por isso é estado com prazo, e não um estado fixo.
  const [reacao, setReacao] = useState(null)

  // A caixa continua no documento enquanto encolhe. Sem isso não haveria o
  // que animar na saída: o React a tiraria da tela no mesmo instante.
  const [saindo, setSaindo] = useState(false)

  useEffect(() => {
    if (!reacao) return undefined
    const relogio = setTimeout(() => setReacao(null), reacao === 'tchau' ? 620 : 780)
    return () => clearTimeout(relogio)
  }, [reacao])

  useEffect(() => {
    if (!saindo) return undefined
    const relogio = setTimeout(() => setSaindo(false), 200)
    return () => clearTimeout(relogio)
  }, [saindo])

  /*
    Fechar passa por aqui, sempre.

    São três caminhos que fecham o chat -- o botão flutuante, o X do cabeçalho
    e a tecla Esc -- e todos precisam disparar a mesma saída: a despedida do
    rosto e o encolhimento da caixa. Deixar cada um chamando `setChatAberto`
    direto faria a caixa sumir seca em dois dos três.
  */
  const fecharChat = () => {
    setSaindo(true)
    setReacao('tchau')
    setChatAberto(false)
  }

  const abrirChat = () => {
    setReacao('feliz')
    setChatAberto(true)
  }

  /*
    Que cara ele faz agora.

    A ordem importa: "pensando" ganha de tudo, porque enquanto a IA trabalha é
    isso que a pessoa precisa ver. A reação do clique vem depois, e some
    sozinha. No resto do tempo ele fica parado -- que é a única cara que segue
    o ponteiro.
  */
  const estadoDoRosto = chatCarregando ? 'pensando' : (reacao || 'parado')

  // Ao abrir o chat, o foco continuava no botao flutuante: quem navega por
  // teclado abria o painel e nao ia para lugar nenhum. Ao fechar, o foco
  // voltava para o inicio da pagina, obrigando a percorrer tudo de novo.
  //
  // O `jaMontou` importa: sem ele, este efeito roda tambem na primeira
  // renderizacao (quando o chat ja nasce fechado) e a pagina abriria com o
  // foco no botao flutuante, no canto da tela, em vez de no comeco. Trocaria
  // um problema de acessibilidade por outro.
  useEffect(() => {
    if (!jaMontou.current) {
      jaMontou.current = true
      return
    }

    if (chatAberto) {
      campoRef.current?.focus()
    } else {
      botaoAbrirRef.current?.focus({ preventScroll: true })
    }
  }, [chatAberto])

  // Esc fecha o painel, que e o comportamento esperado de qualquer janela
  // sobreposta e o unico caminho de saida para quem nao usa mouse.
  useEffect(() => {
    if (!chatAberto) return

    const aoTeclar = (evento) => {
      if (evento.key === 'Escape') fecharChat()
    }

    window.addEventListener('keydown', aoTeclar)
    return () => window.removeEventListener('keydown', aoTeclar)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chatAberto])

  return (
    <div className="fixed bottom-5 right-5 z-50 flex flex-col items-end font-sans">
      {(chatAberto || saindo) && (
        <div
          role="dialog"
          aria-label="Assistente de acessibilidade"
          // Enquanto encolhe, a caixa ainda está na tela mas já não é mais
          // alcançável: o foco já voltou para o botão, e tabular de volta
          // para dentro de algo que está saindo seria confuso.
          inert={saindo || undefined}
          className={`mb-4 flex h-[540px] w-[min(calc(100vw-2rem),400px)] flex-col overflow-hidden rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-2xl ${
            saindo ? 'caixa-sai' : 'caixa-entra'
          }`}
        >
          <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-4 py-3">
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-700 text-white">
                <Bot size={18} aria-hidden="true" />
              </div>
              <div>
                {/*
                  h2, e nao h3: a pagina tem um h1 (o titulo principal) e nada
                  entre ele e este cabecalho. Pular de h1 para h3 quebra a
                  regra `heading-order` do proprio AxeCore -- foi a unica
                  violacao que a auditoria do AcessiLab nele mesmo encontrou.
                  O tamanho visual continua igual; o que muda e a estrutura.
                */}
                <h2 className="text-sm font-semibold leading-tight text-slate-950 dark:text-slate-50">Assistente IA</h2>
                <p className="text-xs text-slate-500 dark:text-slate-400">Ajuda para entender e corrigir erros</p>
              </div>
            </div>
            <button
              type="button"
              onClick={fecharChat}
              className="rounded-md p-2 text-slate-500 dark:text-slate-400 transition hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-100"
              aria-label="Fechar assistente"
            >
              <X size={18} aria-hidden="true" />
            </button>
          </div>

          {/*
            role="log" + aria-live: sem isto, a resposta da IA aparecia na tela
            sem ser anunciada. Quem usa leitor de tela mandava a pergunta e
            ficava no silencio, sem saber se algo aconteceu.
            "polite" (e nao "assertive") porque a resposta pode ser longa e nao
            deve interromper o que a pessoa estiver ouvindo.
          */}
          <div
            role="log"
            aria-live="polite"
            aria-atomic="false"
            aria-label="Conversa com o assistente"
            className="flex flex-1 flex-col gap-3 overflow-y-auto bg-slate-50 dark:bg-slate-800 p-4"
          >
            {mensagens.map((msg, index) => (
              <div
                key={index}
                className={`balao-entra max-w-[92%] rounded-lg border p-3 text-sm shadow-sm ${
                  msg.autor === 'ia'
                    ? 'self-start border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-800 dark:text-slate-200'
                    : 'self-end border-blue-700 bg-blue-700 text-white'
                }`}
              >
                {msg.autor === 'ia' ? (
                  <div className="prose prose-sm prose-slate max-w-none prose-p:leading-relaxed prose-pre:p-0">
                    <ReactMarkdown components={{ code: CodeBlock }}>
                      {msg.texto}
                    </ReactMarkdown>
                  </div>
                ) : (
                  <div className="leading-relaxed">{msg.texto}</div>
                )}
              </div>
            ))}

            {chatCarregando && (
              <div className="flex h-10 w-16 items-center gap-1.5 self-start rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-3 shadow-sm">
                {/* As bolinhas nao dizem nada a quem nao ve a tela. */}
                <span className="sr-only">Escrevendo a resposta...</span>
                <span className="h-2 w-2 animate-bounce rounded-full bg-blue-700" aria-hidden="true"></span>
                <span className="h-2 w-2 animate-bounce rounded-full bg-blue-700 delay-100" aria-hidden="true"></span>
                <span className="h-2 w-2 animate-bounce rounded-full bg-blue-700 delay-200" aria-hidden="true"></span>
              </div>
            )}

            <div ref={chatFimRef} />
          </div>

          <div className="border-t border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-3">
            <div className="flex overflow-hidden rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 focus-within:border-blue-600 focus-within:ring-4 focus-within:ring-blue-100">
              <input
                ref={campoRef}
                type="text"
                aria-label="Sua pergunta para o assistente"
                value={inputChat}
                onChange={(event) => setInputChat(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !chatCarregando) enviarMensagemIA(inputChat)
                }}
                placeholder="Pergunte como resolver um erro..."
                className="min-w-0 flex-1 bg-transparent px-3 py-3 text-sm text-slate-800 dark:text-slate-200 outline-none placeholder:text-slate-400"
              />
              <button
                type="button"
                onClick={() => enviarMensagemIA(inputChat)}
                disabled={chatCarregando || !inputChat.trim()}
                className="m-1 inline-flex items-center justify-center rounded-md bg-blue-700 px-3 text-white transition hover:bg-blue-800 disabled:cursor-not-allowed disabled:bg-blue-300"
                aria-label="Enviar mensagem"
              >
                <Send size={17} aria-hidden="true" />
              </button>
            </div>
          </div>
        </div>
      )}

      {/*
        O botão agora mostra o rosto o tempo todo, inclusive com o chat aberto
        -- antes ele virava um "X". Quem fecha pelo botão continua tendo o quê
        clicar, o `aria-label` diz o que o clique faz, e a caixa tem o seu
        próprio X no cabeçalho. Em troca, o assistente pode se despedir na
        saída, que é o momento em que ele tem mais graça.
      */}
      <button
        ref={botaoAbrirRef}
        type="button"
        aria-expanded={chatAberto}
        onClick={() => (chatAberto ? fecharChat() : abrirChat())}
        className="grupo-assistente flex h-14 w-14 items-center justify-center rounded-full border border-blue-700 bg-blue-700 text-white shadow-xl transition hover:bg-blue-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-slate-950"
        aria-label={chatAberto ? 'Fechar assistente IA' : 'Abrir assistente IA'}
      >
        <AssistenteRosto estado={estadoDoRosto} seguirPonteiro={!chatAberto} />
      </button>
    </div>
  )
}
