// O endereco que a pessoa digitou, do jeito que a analise precisa.
//
// O padrao continua sendo completar com https://, que e o que um site publicado
// usa. Duas excecoes, que sao justamente o que o aplicativo existe para
// analisar (Etapa 8 do PLANO_MELHORIAS.md):
//
//  - o proprio computador ("localhost:5500"): servidor de desenvolvimento
//    quase nunca tem https, e "https://localhost:5500" simplesmente nao abre;
//  - um caminho de arquivo ("C:\Users\aluno\site\index.html"): nao e endereco
//    web, e colar "https://" na frente o estragaria. Quem entende o caminho e
//    o backend.
//
// No site publicado, essas duas chegam ao servidor e sao recusadas com uma
// mensagem que aponta o aplicativo -- melhor que um erro de endereco mal
// formado.
const JA_TEM_ESQUEMA = /^(https?|file):\/\//i
const CAMINHO_DO_WINDOWS = /^"?[a-z]:[\\/]/i
const PROPRIO_COMPUTADOR = /^(localhost|127(\.\d{1,3}){3}|\[::1\]|10(\.\d{1,3}){3}|192\.168(\.\d{1,3}){2}|172\.(1[6-9]|2\d|3[01])(\.\d{1,3}){2})(:\d+)?([/?#]|$)/i

export function tratarEndereco(texto) {
  const limpo = texto.trim()

  if (JA_TEM_ESQUEMA.test(limpo)) return limpo
  if (CAMINHO_DO_WINDOWS.test(limpo)) return limpo
  if (PROPRIO_COMPUTADOR.test(limpo)) return 'http://' + limpo

  return 'https://' + limpo
}
