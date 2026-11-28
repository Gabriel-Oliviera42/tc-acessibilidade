import { Download, Moon, Sun } from 'lucide-react'

import Marca from './Marca'

export default function AppHeader({
  aoAbrirAplicativo,
  botaoAplicativoRef,
  mostrarBotaoAplicativo = true,
  escuro,
  alternarTema,
}) {
  return (
    <header className="border-b border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900/95">
      <div className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between gap-3 px-4 sm:px-6">
        {/*
          A marca substituiu o quadradinho "AL" com o nome escrito ao lado.
          Eram duas coisas dizendo a mesma coisa; agora e uma so, com o pingo
          do "i" no lugar do ponto -- e que gira ao ser clicado.
        */}
        <div className="min-w-0">
          <Marca />
          {/*
            A frase explicativa sai no celular. Em 390px ela tomava tres linhas
            e espremia a marca ate parti-la ao meio. O nome sozinho ja diz o
            que precisa; a explicacao volta a partir do tablet.
          */}
          <p className="mt-0.5 hidden text-xs text-slate-500 dark:text-slate-400 sm:block">
            Auditoria de acessibilidade com IA
          </p>
        </div>

        <nav className="flex shrink-0 items-center gap-2">
          {/*
            aria-pressed diz ao leitor de tela se o modo escuro esta ligado ou
            desligado. Sem ele, o botao seria anunciado so como "Modo escuro",
            sem dizer em que estado esta -- e a pessoa nao saberia o que o
            clique vai fazer.
          */}
          <button
            type="button"
            onClick={alternarTema}
            aria-pressed={escuro}
            title={escuro ? 'Voltar ao modo claro' : 'Usar o modo escuro'}
            className="inline-flex h-10 w-10 items-center justify-center rounded-md border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-300 transition hover:border-slate-400 dark:hover:border-slate-500 hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            {escuro
              ? <Sun size={17} aria-hidden="true" />
              : <Moon size={17} aria-hidden="true" />}
            <span className="sr-only">
              {escuro ? 'Modo escuro ligado' : 'Modo escuro desligado'}
            </span>
          </button>

          {/*
            O botao "Configuracoes" saiu daqui.

            Ele nao abria nada: so mostrava um aviso de "em breve". A ideia foi
            abandonada pelo dono do projeto, e um botao que existe para avisar
            que nao existe e pior que botao nenhum -- numa demonstracao, alguem
            clica e a impressao que fica e de coisa pela metade.
          */}
          {mostrarBotaoAplicativo && (
            <button
              ref={botaoAplicativoRef}
              type="button"
              onClick={aoAbrirAplicativo}
              aria-haspopup="dialog"
              className="inline-flex items-center gap-2 rounded-md bg-slate-950 px-2.5 py-2 text-sm font-medium text-white transition hover:bg-slate-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:ring-offset-2 sm:px-3 dark:bg-blue-700 dark:hover:bg-blue-600 dark:focus-visible:ring-offset-slate-900"
            >
              <Download size={16} aria-hidden="true" />
              {/*
                No celular fica so o icone.

                Com as palavras escritas, a barra de cima tomava quase 300 dos
                390px de um telefone e a marca era espremida ate sumir. O texto
                continua no documento -- `sr-only` esconde dos olhos, nao do
                leitor de tela --, entao o botao segue tendo nome para quem navega
                por audio. A partir do tablet ele reaparece.
              */}
              <span className="sr-only sm:not-sr-only">Baixar app</span>
            </button>
          )}
        </nav>
      </div>
    </header>
  )
}
