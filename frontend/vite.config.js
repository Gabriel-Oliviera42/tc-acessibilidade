import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],

  build: {
    rollupOptions: {
      output: {
        // Separa as bibliotecas do codigo do projeto.
        //
        // Antes era tudo um arquivo so. Toda vez que qualquer linha do
        // AcessiLab mudava, o visitante baixava React e todas as bibliotecas de
        // novo -- mesmo elas nao tendo mudado nada.
        //
        // Separadas, as bibliotecas ficam guardadas no navegador entre
        // versoes, e um deploy so faz baixar de novo a parte que mudou.
        // Escolhido por funcao, e nao por lista de nomes.
        //
        // Com a lista simples ["react", "react-dom"], o React 19 acabava quase
        // todo no pacote do app: ele entra por caminhos que a lista nao cobre,
        // como "react/jsx-runtime" e "react-dom/client". O pacote separado
        // ficava com 3 KB e nao servia para nada.
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined

          // O realce de codigo e o markdown so aparecem quando a IA responde
          // com um exemplo. Sao a maior parte do peso das bibliotecas.
          if (
            id.includes('react-syntax-highlighter') ||
            id.includes('react-markdown') ||
            id.includes('refractor') ||
            id.includes('prismjs')
          ) {
            return 'codigo'
          }

          // React e o que menos muda entre versoes do AcessiLab.
          if (/[\\/]node_modules[\\/](react|react-dom|scheduler)[\\/]/.test(id)) {
            return 'react'
          }

          return 'bibliotecas'
        },
      },
    },
  },

  server: {
    // Em producao quem liga o site ao backend e o Nginx (ver nginx.conf):
    // ele recebe tudo na porta 8081 e encaminha /analisar e /chat para a API.
    //
    // Rodando na maquina do desenvolvedor sem Docker, nao existe Nginx. Sem
    // esta ponte, o site abriria normalmente mas toda analise falharia com
    // erro de conexao -- porque o pedido iria para o proprio Vite, na 5173,
    // que nao sabe o que fazer com ele.
    //
    // Isto vale SOMENTE para o servidor de desenvolvimento. O `vite build` nao
    // gera proxy nenhum, entao producao continua exatamente como esta.
    proxy: {
      '/analisar': 'http://127.0.0.1:8000',
      '/chat': 'http://127.0.0.1:8000',
      '/health': 'http://127.0.0.1:8000',
    },
  },

  // `npm run preview` serve os arquivos JA MONTADOS, do jeito que o servidor
  // vai servir. E a forma mais proxima de testar producao sem Docker: se algo
  // so quebra depois do empacotamento, aparece aqui e nao no `npm run dev`.
  //
  // Precisa da mesma ponte para a API, porque em producao quem faz isso e o
  // Nginx, que aqui nao existe.
  preview: {
    proxy: {
      '/analisar': 'http://127.0.0.1:8000',
      '/chat': 'http://127.0.0.1:8000',
      '/health': 'http://127.0.0.1:8000',
    },
  },
})
