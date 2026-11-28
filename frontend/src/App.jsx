import { useEffect, useRef, useState } from 'react'
import axios from 'axios'
import AppHeader from './components/AppHeader'
import AnalysisStatus from './components/AnalysisStatus'
import AnalysisSummary from './components/AnalysisSummary'
import ChatWidget from './components/ChatWidget'
import IssueList from './components/IssueList'
import ProjectFooter from './components/ProjectFooter'
import UrlAnalyzerForm from './components/UrlAnalyzerForm'
import { useTema } from './useTema'
import { tratarEndereco } from './endereco'
import SitePreview from './components/SitePreview'
import PainelDividido from './components/PainelDividido'
import ModalAplicativo from './components/ModalAplicativo'
import { CheckCircle2, ListChecks, WandSparkles } from 'lucide-react'

// Quanto tempo, no maximo, vale a pena continuar perguntando "ja acabou?".
//
// O limite do servidor para uma tarefa e de 150 segundos. As 70 tentativas
// abaixo, com os intervalos de `intervaloDaTentativa`, dao cerca de 3 minutos
// e meio de espera: folga suficiente para uma analise lenta que ainda esta
// viva, e curto o bastante para nao deixar ninguem olhando uma tela girando
// quando o trabalhador morreu.
const MAX_TENTATIVAS = 70

// O intervalo comeca curto, para uma analise rapida terminar rapido na tela, e
// vai aumentando, para nao martelar o servidor durante uma analise longa.
function intervaloDaTentativa(tentativa) {
  // A primeira pergunta sai na hora. Antes ela tambem esperava um segundo, e
  // esse segundo era desperdicio puro.
  if (tentativa === 0) return 0

  // Os primeiros cinco segundos sao perguntados de 400 em 400ms.
  //
  // Uma analise inteira leva de 3 a 5 segundos, e o relatorio fica pronto
  // antes disso -- por volta dos 2,4s, antes da foto. Perguntando so de
  // segundo em segundo, a lista podia ficar ate um segundo inteiro pronta no
  // servidor sem aparecer na tela. Sao umas sete perguntas a mais, de 10ms
  // cada; o ganho e maior que o custo.
  if (tentativa < 12) return 400

  // Passou disso, e analise demorada: vai espacando, para nao martelar o
  // servidor enquanto alguem espera um site pesado.
  if (tentativa < 25) return 1000
  if (tentativa < 45) return 2500
  return 5000
}

// setTimeout que respeita cancelamento: sem isto, cancelar uma analise ainda
// deixaria a espera de 2 segundos correndo ate o fim.
function esperar(ms, sinal) {
  return new Promise((resolve, reject) => {
    const id = setTimeout(resolve, ms)

    sinal?.addEventListener(
      'abort',
      () => {
        clearTimeout(id)
        reject(new DOMException('cancelado', 'AbortError'))
      },
      { once: true }
    )
  })
}

function foiCancelado(error) {
  return (
    error?.name === 'AbortError' ||
    error?.name === 'CanceledError' ||
    error?.code === 'ERR_CANCELED'
  )
}

// O backend responde com uma mensagem pronta para o usuario em varios casos:
// limite de uso (429), fila fora do ar (503) e erro de validacao (422).
// Sem isto, todos eles virariam "Erro ao conectar com o servidor" na tela,
// escondendo justamente a explicacao que ajudaria a pessoa.
function mensagemDeErro(error, padrao) {
  const dados = error?.response?.data

  if (typeof dados?.mensagem === 'string' && dados.mensagem.trim()) {
    return dados.mensagem
  }

  // Formato de erro de validacao do FastAPI.
  if (Array.isArray(dados?.detail) && dados.detail.length > 0) {
    return 'Confira o que foi enviado: algum campo esta vazio ou longo demais.'
  }

  return padrao
}

function App() {
  const { escuro, alternarTema } = useTema()

  const [url, setUrl] = useState('')
  const [resultado, setResultado] = useState(null)
  const [carregando, setCarregando] = useState(false)
  const [erroBackend, setErroBackend] = useState(null)
  const [statusAnalise, setStatusAnalise] = useState('')
  // Quando a analise comecou, para a faixa de status poder contar os
  // segundos. `null` quer dizer que nao ha analise em andamento.
  const [analiseComecouEm, setAnaliseComecouEm] = useState(null)
  const [erroDeCampo, setErroDeCampo] = useState('')
  const [modalAppAberto, setModalAppAberto] = useState(false)
  const [ehAplicativo, setEhAplicativo] = useState(
    () => typeof window !== 'undefined' && Boolean(window.pywebview)
  )
  const [ticketAtual, setTicketAtual] = useState(null)
  // Chave do problema em foco, compartilhada entre a lista e a foto: e ela que
  // liga os dois sentidos (clicar no erro destaca o retangulo, e vice-versa).
  const [erroSelecionado, setErroSelecionado] = useState(null)

  const [chatAberto, setChatAberto] = useState(false)
  const [mensagens, setMensagens] = useState([
    { autor: 'ia', texto: 'Ola! Sou seu assistente de acessibilidade.' }
  ])
  const [inputChat, setInputChat] = useState('')
  const [chatCarregando, setChatCarregando] = useState(false)

  const chatFimRef = useRef(null)
  const botaoAppRef = useRef(null)

  // Guarda o cancelador da analise em andamento, para que uma analise nova
  // possa interromper a anterior.
  const cancelarAnaliseRef = useRef(null)

  useEffect(() => {
    chatFimRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [mensagens])

  // Sair da pagina no meio de uma analise deixava o laco de perguntas rodando
  // e tentando escrever num componente que ja nao existe.
  useEffect(() => {
    return () => cancelarAnaliseRef.current?.abort()
  }, [])

  // Descobre se esta tela esta rodando dentro do aplicativo para Windows.
  // Dentro dele, esconder "Baixar app" evita oferecer download do proprio
  // programa, e o texto inicial passa a mencionar localhost e arquivos .html.
  useEffect(() => {
    let ativo = true
    const aoPronto = () => {
      if (ativo) setEhAplicativo(true)
    }

    window.addEventListener('pywebviewready', aoPronto)

    axios
      .get('/health', { timeout: 3000 })
      .then((res) => {
        if (ativo && res.data?.ambiente === 'aplicativo') {
          setEhAplicativo(true)
        }
      })
      .catch(() => {})

    return () => {
      ativo = false
      window.removeEventListener('pywebviewready', aoPronto)
    }
  }, [])

  const contagem = {
    critical: resultado?.erros?.filter(e => e.impacto === 'critical').length || 0,
    serious: resultado?.erros?.filter(e => e.impacto === 'serious').length || 0,
    moderate: resultado?.erros?.filter(e => e.impacto === 'moderate').length || 0,
    minor: resultado?.erros?.filter(e => e.impacto === 'minor').length || 0,
  }

  const telaInicial = !carregando && !erroBackend && !resultado

  // A ordem dos problemas mora aqui, e nao dentro da lista.
  //
  // E ela que da o NUMERO de cada problema, e o mesmo numero aparece na
  // etiqueta sobre a foto. Se cada lado ordenasse por conta, o "3" da lista
  // poderia ser o "7" da foto -- e a ligacao entre os dois viraria mentira.
  const GRAVIDADE = { critical: 0, serious: 1, moderate: 2, minor: 3 }

  const problemasOrdenados = [...(resultado?.erros || [])].sort((a, b) => {
    const pesoA = GRAVIDADE[a.impacto] ?? 99
    const pesoB = GRAVIDADE[b.impacto] ?? 99
    if (pesoA !== pesoB) return pesoA - pesoB
    return String(a.id).localeCompare(String(b.id))
  })

  const chavesComMarca = new Set(
    (resultado?.captura?.marcas || []).map((marca) => marca.chave)
  )

  const analisarSite = async () => {
    // Antes aqui havia um alert() do navegador. Ele interrompe a pessoa, nao
    // aponta para o campo com problema e some sem deixar rastro -- justamente
    // o oposto do que uma ferramenta de acessibilidade deveria fazer.
    if (!url.trim()) {
      setErroDeCampo('Digite o endereco de um site para analisar.')
      document.getElementById('url-analise')?.focus()
      document.getElementById('url-analise-compacta')?.focus()
      return
    }

    setErroDeCampo('')

    const urlTratada = tratarEndereco(url)
    if (urlTratada !== url.trim()) {
      setUrl(urlTratada)
    }

    // Cancela uma analise anterior que ainda esteja rodando.
    //
    // Sem isto, clicar "Analisar" duas vezes criava DOIS lacos de perguntas ao
    // mesmo tempo, os dois escrevendo no mesmo estado. Quem aparecia na tela
    // era o que respondesse por ultimo -- podia ser o relatorio da URL antiga,
    // com a URL nova no campo. Silencioso e confuso.
    cancelarAnaliseRef.current?.abort()

    const controle = new AbortController()
    cancelarAnaliseRef.current = controle

    setCarregando(true)
    setErroBackend(null)
    setResultado(null)
    setAnaliseComecouEm(Date.now())
    // Esta frase fica na tela ate o backend mandar a proxima. No servidor isso
    // dura um piscar de olhos; na maquina local, onde a analise roda dentro do
    // proprio pedido, ela dura a analise inteira -- entao precisa ser verdade
    // nos dois casos. A anterior dizia "Enviando URL para analise...", o que
    // fazia parecer travado enquanto o trabalho todo acontecia.
    setStatusAnalise('Analisando o site. Isso leva alguns segundos.')

    try {
      const response = await axios.post(
        '/analisar',
        { url: urlTratada },
        { signal: controle.signal }
      )
      const ticketId = response.data.ticket_id
      setTicketAtual(ticketId)
      setErroSelecionado(null)
      setStatusAnalise(response.data.mensagem || 'Analise colocada na fila.')

      if (!ticketId) {
        setErroBackend('Nao foi possivel gerar um ticket de analise.')
        return
      }

      let finalizado = false
      let tentativas = 0

      // Antes o laco era `while (!finalizado)`, sem limite nenhum. Se o
      // trabalhador morresse, a resposta ficava eternamente "na fila": a tela
      // girava para sempre e o navegador batia no servidor a cada 2 segundos,
      // sem parar. Agora existe um teto, e estourar o teto vira uma mensagem.
      while (!finalizado && tentativas < MAX_TENTATIVAS) {
        await esperar(intervaloDaTentativa(tentativas), controle.signal)
        tentativas += 1

        const statusResponse = await axios.get(
          `/analisar/status/${ticketId}`,
          { signal: controle.signal }
        )
        const {
          estado,
          resultado: resultadoAnalise,
          resultado_parcial: resultadoParcial,
          erro,
          mensagem,
          status,
        } = statusResponse.data

        setStatusAnalise(mensagem || status || 'Processando analise...')

        // O relatorio chega antes da foto da pagina, e a foto leva mais de um
        // segundo. Mostrar a lista agora deixa a tela util enquanto o resto
        // termina -- e o painel do site comeca fechado mesmo, entao ninguem
        // esta olhando a foto neste momento.
        //
        // A espera continua: o SUCCESS traz o mesmo resultado, ja com a
        // captura, e substitui este.
        if (resultadoParcial && estado === 'PROGRESS') {
          setResultado(resultadoParcial)
        }

        if (estado === 'SUCCESS') {
          if (resultadoAnalise?.status === 'erro' || resultadoAnalise?.error) {
            setErroBackend(
              resultadoAnalise.mensagem ||
              resultadoAnalise.error ||
              'Nao foi possivel concluir a analise deste site agora.'
            )
          } else {
            setResultado(resultadoAnalise)
          }

          finalizado = true
        } else if (estado === 'FAILURE') {
          setErroBackend(
            mensagem ||
            erro ||
            'Nao foi possivel concluir a analise por uma falha interna.'
          )
          finalizado = true
        }
      }

      if (!finalizado) {
        setErroBackend(
          'A analise esta demorando mais do que o esperado e paramos de aguardar. ' +
          'Tente novamente em alguns minutos.'
        )
      }
    } catch (error) {
      // Cancelamento nao e erro: foi o proprio usuario pedindo outra analise.
      if (foiCancelado(error)) return

      console.error(error)
      setErroBackend(
        mensagemDeErro(error, 'Nao foi possivel falar com o servidor. Tente novamente.')
      )
    } finally {
      // Se outra analise ja tomou o lugar desta, quem manda na tela e ela.
      if (cancelarAnaliseRef.current === controle) {
        cancelarAnaliseRef.current = null
        setCarregando(false)
        setStatusAnalise('')
        // Para o relogio da faixa de status. Sem isto ele continuaria contando
        // depois de a analise ter acabado -- um setInterval vivo pelo resto da
        // visita, re-renderizando a cada segundo a toa.
        setAnaliseComecouEm(null)
      }
    }
  }

  const enviarMensagemIA = async (textoUsuario) => {
    if (!textoUsuario.trim()) return

    setMensagens(prev => [...prev, { autor: 'usuario', texto: textoUsuario }])
    setInputChat('')
    setChatCarregando(true)

    try {
      // O teto aqui e maior que o do servidor (30s) de proposito: assim, numa
      // demora do Gemini, quem responde e o backend, com a mensagem amigavel
      // dele. Este timeout e a rede de baixo -- para o caso de a resposta nem
      // chegar a sair do servidor.
      const response = await axios.post(
        '/chat',
        { mensagem: textoUsuario },
        { timeout: 45000 }
      )
      const respostaDaIA = response.data.resposta

      // O backend ja manda a mensagem escrita para o usuario final. Colar um
      // "Atencao:" na frente so deixava a frase estranha ("Atencao: O
      // assistente nao esta disponivel") sem acrescentar nada.
      const textoParaMostrar = respostaDaIA.status === 'sucesso'
        ? respostaDaIA.dados
        : respostaDaIA.mensagem

      setMensagens(prev => [...prev, { autor: 'ia', texto: textoParaMostrar }])
    } catch (error) {
      console.error(error)
      setMensagens(prev => [
        ...prev,
        { autor: 'ia', texto: mensagemDeErro(error, 'Erro de conexao com a IA.') },
      ])
    } finally {
      setChatCarregando(false)
    }
  }

  const perguntarSobreErro = (erro) => {
    setChatAberto(true)
    const prompt = `Encontrei este erro: "${erro.descricao}". Elemento afetado: ${erro.elemento_html}. Como resolvo?`
    enviarMensagemIA(prompt)
  }

  // O fundo da pagina usa o tom mais ESCURO da escala, e nao o do meio.
  //
  // No modo claro a hierarquia e: pagina cinza claro, paineis brancos -- os
  // paineis sao mais claros que o fundo e por isso "saltam". No escuro isso
  // precisa se inverter: pagina quase preta (slate-950), paineis um degrau
  // acima (slate-900), areas de apoio mais um (slate-800).
  //
  // A conversao automatica tinha mapeado o fundo para slate-800, deixando a
  // pagina mais clara que os paineis e achatando a hierarquia inteira.
  return (
    <div className="flex min-h-screen flex-col bg-slate-50 dark:bg-slate-950 font-sans text-slate-950 dark:text-slate-50">
      {/*
        Link para pular direto ao conteudo.

        Quem navega por teclado precisa atravessar o cabecalho inteiro em toda
        pagina antes de chegar no campo de URL. Este link e o primeiro elemento
        focavel da pagina: fica invisivel ate receber foco, e entao aparece.
        E uma das primeiras coisas que um avaliador de acessibilidade procura.
      */}
      <a
        href="#conteudo-principal"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[60] focus:rounded-md focus:bg-blue-700 focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-white focus:outline-none focus:ring-4 focus:ring-blue-200"
      >
        Pular para o conteudo
      </a>

      <AppHeader
        aoAbrirAplicativo={() => setModalAppAberto(true)}
        botaoAplicativoRef={botaoAppRef}
        mostrarBotaoAplicativo={!ehAplicativo}
        escuro={escuro}
        alternarTema={alternarTema}
      />

      {telaInicial ? (
        <>
          <main id="conteudo-principal" tabIndex={-1} className="mx-auto flex w-full max-w-6xl flex-1 flex-col justify-center px-4 py-10 sm:px-6">
            <section className="mx-auto w-full max-w-4xl text-center">
              <h1 className="mx-auto max-w-3xl text-4xl font-semibold tracking-normal text-slate-950 dark:text-slate-50 sm:text-5xl">
                Teste a acessibilidade do seu site
              </h1>
              <p className="mx-auto mt-5 max-w-2xl text-base leading-7 text-slate-600 dark:text-slate-400">
                {ehAplicativo
                  ? 'Informe uma URL publica, um endereco localhost ou o caminho de um arquivo .html do seu computador para gerar um relatorio organizado e pedir ajuda da IA.'
                  : 'Informe uma URL publica para receber um relatorio organizado, entender o que precisa de atencao e pedir ajuda da IA para corrigir os pontos encontrados.'}
              </p>

              <div className="mt-8">
                <UrlAnalyzerForm
                  url={url}
                  setUrl={setUrl}
                  analisarSite={analisarSite}
                  carregando={carregando}
                  erroDeCampo={erroDeCampo}
                  limparErroDeCampo={() => setErroDeCampo('')}
                  ehAplicativo={ehAplicativo}
                />
              </div>

              <div className="mx-auto mt-6 grid max-w-3xl gap-3 text-left sm:grid-cols-3">
                <div className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-3">
                  <CheckCircle2 size={18} className="text-blue-700 dark:text-blue-400" aria-hidden="true" />
                  <p className="mt-2 text-sm font-semibold text-slate-950 dark:text-slate-50">Analise automatica</p>
                  <p className="mt-1 text-xs leading-5 text-slate-600 dark:text-slate-400">O sistema carrega a pagina e procura problemas comuns.</p>
                </div>
                <div className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-3">
                  <ListChecks size={18} className="text-blue-700 dark:text-blue-400" aria-hidden="true" />
                  <p className="mt-2 text-sm font-semibold text-slate-950 dark:text-slate-50">Relatorio claro</p>
                  <p className="mt-1 text-xs leading-5 text-slate-600 dark:text-slate-400">Os achados aparecem por gravidade e elemento afetado.</p>
                </div>
                <div className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-3">
                  <WandSparkles size={18} className="text-blue-700 dark:text-blue-400" aria-hidden="true" />
                  <p className="mt-2 text-sm font-semibold text-slate-950 dark:text-slate-50">Ajuda com IA</p>
                  <p className="mt-1 text-xs leading-5 text-slate-600 dark:text-slate-400">Peça explicacoes e exemplos de correcao quando precisar.</p>
                </div>
              </div>
            </section>
          </main>

          <ProjectFooter />
        </>
      ) : (
        <>
          {/*
            A tela de relatorio e mais larga que a inicial (1152px -> 1600px).

            Ela deixou de ser uma pagina de leitura e virou area de trabalho:
            relatorio e site lado a lado. Com a largura antiga, fechar o
            relatorio dava so 83% do tamanho real a foto; agora chega aos 100%,
            que e o que torna o texto do site legivel sem botao de zoom nenhum.
          */}
          <main id="conteudo-principal" tabIndex={-1} className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-6 sm:px-6">
            <section className="mb-5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-4">
              <UrlAnalyzerForm
                url={url}
                setUrl={setUrl}
                analisarSite={analisarSite}
                carregando={carregando}
                compact
                erroDeCampo={erroDeCampo}
                limparErroDeCampo={() => setErroDeCampo('')}
                ehAplicativo={ehAplicativo}
              />
            </section>

            {/*
              O titulo da pagina quando ainda nao ha relatorio.

              Com resultado, quem faz o <h1> e o AnalysisSummary: e o titulo do
              site analisado. Sem resultado -- analise em andamento, ou que
              falhou -- o AnalysisSummary nao desenha nada, e a tela ficava sem
              nenhum <h1>. Uma pagina sem titulo de nivel um deixa quem usa
              leitor de tela sem saber onde chegou, e e violacao da regra
              `page-has-heading-one` do proprio AxeCore.

              Passou despercebido ate agora porque a auditoria so olhava telas
              que tinham dado certo. Agora ela audita a tela de erro tambem.

              `sr-only`: nao ha relatorio nenhum para anunciar na tela: o titulo
              existe para dar nome a pagina, nao para ocupar espaco.
            */}
            {!resultado && (
              <h1 className="sr-only">Relatorio de acessibilidade</h1>
            )}

            <AnalysisSummary resultado={resultado} contagem={contagem} />

            <div className="mt-5">
              <AnalysisStatus
                statusAnalise={statusAnalise}
                erroBackend={erroBackend}
                desde={analiseComecouEm}
              />
            </div>

            {/*
              Relatorio e site dividindo a tela, com a barra do meio arrastavel.

              A barra E o zoom: a foto sempre ocupa a largura disponivel, entao
              puxar a barra para a esquerda faz a pagina crescer, e fechar o
              relatorio da a tela inteira ao site -- que e quando a foto chega
              ao tamanho real. Um seletor de zoom seria um segundo jeito de
              fazer exatamente a mesma coisa.
            */}
            <PainelDividido
              rotuloEsquerda="Problemas encontrados"
              rotuloDireita="Visual do site"
              cabecalhoEsquerda={
                <div className="flex items-center justify-between gap-3 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
                  <h2 className="text-sm font-semibold text-slate-950 dark:text-slate-50">
                    Problemas encontrados
                  </h2>
                  <span className="font-mono text-xs text-slate-500 dark:text-slate-400">
                    {problemasOrdenados.length} no total
                  </span>
                </div>
              }
              cabecalhoDireita={
                <div className="flex items-center justify-between gap-3 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
                  <h2 className="text-sm font-semibold text-slate-950 dark:text-slate-50">
                    Visual do site
                  </h2>
                  <span className="font-mono text-xs text-slate-500 dark:text-slate-400">
                    {chavesComMarca.size} marcados na foto
                  </span>
                </div>
              }
            >
              <IssueList
                resultado={resultado}
                problemas={problemasOrdenados}
                perguntarSobreErro={perguntarSobreErro}
                erroSelecionado={erroSelecionado}
                chavesComMarca={chavesComMarca}
                aoSelecionar={setErroSelecionado}
              />

              <SitePreview
                ticketId={ticketAtual}
                captura={resultado?.captura}
                aindaAnalisando={carregando}
                problemas={problemasOrdenados}
                erroSelecionado={erroSelecionado}
                aoSelecionarMarca={setErroSelecionado}
              />
            </PainelDividido>
          </main>

          <ProjectFooter compact />
        </>
      )}

      <ChatWidget
        chatAberto={chatAberto}
        setChatAberto={setChatAberto}
        mensagens={mensagens}
        inputChat={inputChat}
        setInputChat={setInputChat}
        enviarMensagemIA={enviarMensagemIA}
        chatCarregando={chatCarregando}
        chatFimRef={chatFimRef}
      />

      {!ehAplicativo && (
        <ModalAplicativo
          aberto={modalAppAberto}
          aoFechar={() => setModalAppAberto(false)}
          botaoRetornoRef={botaoAppRef}
        />
      )}
    </div>
  )
}

export default App
