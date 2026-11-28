# AcessiLab para Windows

O aplicativo é o mesmo AcessiLab do site, rodando inteiro no computador de
quem baixou. A diferença que importa: **ele analisa o site que a pessoa ainda
está construindo** — um `http://localhost:5500` do Live Server, ou um
`index.html` aberto com dois cliques. O site não alcança isso, e não deve
alcançar (ver `PLANO_MELHORIAS.md`, Etapas 1.1 e 8).

| | Site (servidor da faculdade) | Aplicativo |
|---|---|---|
| Sites publicados na internet | analisa | analisa |
| `localhost` e arquivos `.html` do computador | recusa, e indica o aplicativo | analisa |
| Onde a análise roda | no servidor | no computador da pessoa |
| Assistente de IA | no servidor | pergunta ao servidor (precisa de internet) |
| Limite de análises | 10 a cada 10 minutos | nenhum |

## Montar

Um comando, a partir da raiz do projeto:

```powershell
powershell -ExecutionPolicy Bypass -File desktop\montar_aplicativo.ps1
```

Ele prepara tudo, empacota, **confere que nenhuma chave foi junto**, roda o
autoteste do próprio `.exe` e gera `desktop\dist\AcessiLab-Windows.zip`.

Precisa de Python 3.11 (`py -3.11`) e Node instalados **nesta** máquina. Quem
baixa o aplicativo não precisa de nada.

## Os arquivos desta pasta

| Arquivo | Para quê |
|---|---|
| `acessilab.py` | o programa: liga o backend e abre a janela |
| `autoteste.py` | o teste que o `.exe` roda em si mesmo (`--verificar`) |
| `acessilab.spec` | a receita do empacotamento (PyInstaller) |
| `montar_aplicativo.ps1` | monta, confere e compacta |
| `requirements-aplicativo.txt` | as bibliotecas: as do backend, mais a janela e o empacotador |
| `gerar_icone.py`, `icone.ico` | o ícone (o "i" com o losango da marca) |

## Testar num computador limpo

O aplicativo pode funcionar nesta máquina só porque ela já tem Python, Node e
Playwright. **O único teste que prova o contrário é rodar num Windows sem
nada disso.** O jeito mais fácil é a Área Restrita do Windows (Windows Sandbox),
que o Windows 11 Pro já tem: um Windows novinho, que some quando você fecha.

1. Ligue a Área Restrita, uma vez só: menu Iniciar → "Ativar ou desativar
   recursos do Windows" → marque **Área Restrita do Windows** → reinicie.
2. Abra "Área Restrita do Windows" pelo menu Iniciar.
3. Copie o `AcessiLab-Windows.zip` do seu computador e cole dentro dela.
4. Extraia o `.zip` e abra `AcessiLab\AcessiLab.exe`.
5. O Windows vai mostrar **"O Windows protegeu o computador"**. Clique em
   **Mais informações** → **Executar assim mesmo**. (Ver "O aviso do Windows",
   abaixo.)
6. Analise um site público, por exemplo `https://www.w3.org/WAI/`.
7. Faça o teste do estudante. Crie uma pasta com um `index.html` contendo
   `<img src="x.png">`, copie o caminho do arquivo pela barra do Explorer e
   cole no AcessiLab. Tem de aparecer o problema de imagem sem texto
   alternativo.
8. Pergunte algo à IA. Isso só funciona com o servidor da faculdade no ar e
   já atualizado.

Também vale num PC da faculdade, sem instalar nada: o `.zip` extraído roda de
qualquer pasta, inclusive de um pendrive.

### O autoteste

Sem janela, sem clicar em nada: `AcessiLab.exe --verificar`. Ele analisa um
`.html` local e um site em `localhost`, e mostra o resultado numa caixa de
mensagem. O mesmo texto fica em `%LOCALAPPDATA%\AcessiLab\autoteste.txt`.

## O aviso do Windows

Programa baixado da internet sem **assinatura digital** faz o Windows mostrar
"O Windows protegeu o computador". Assinatura digital é um certificado pago,
de centenas de reais por ano, que identifica quem publicou o programa. Para um
TCC não compensa.

Não é defeito, e não dá para evitar sem o certificado. O que dá para fazer é
**avisar na página de download**, com o passo a passo de "Mais informações →
Executar assim mesmo". Na apresentação, use um computador em que o aplicativo
já foi aberto uma vez: o aviso só aparece na primeira vez.

## Quando algo não funcionar

O aplicativo escreve tudo o que faz em `%LOCALAPPDATA%\AcessiLab\acessilab.log`
(cole esse caminho na barra do Explorer). É esse arquivo que diz o porquê.

## Publicar

O `.zip` vai para o **GitHub Releases** do repositório, e não para o
repositório em si: ~190 MB não cabem bem no Git, e o GitHub entrega o arquivo
de qualquer rede — inclusive se a da faculdade bloquear a porta 8081.

Publicar é ação sua (é a sua conta do GitHub):

```bash
gh release create app-v1.0.0 desktop/dist/AcessiLab-Windows.zip --title "AcessiLab para Windows 1.0.0" --notes "Primeira versão do aplicativo."
```

O link fixo para o botão do site fica:
`https://github.com/Gabriel-Oliviera42/tc-acessibilidade/releases/latest/download/AcessiLab-Windows.zip`

## Antes da versão final

- **Fixar as versões das bibliotecas** (item 0.1 do plano, o `pip freeze` do
  servidor) e montar de novo. Hoje o aplicativo instala a versão mais nova de
  cada uma. Com versões diferentes do servidor, a contagem de problemas pode
  sair diferente dos números publicados no TCC.
- **Atualizar o servidor.** A IA do aplicativo pergunta ao servidor; com o
  servidor na versão antiga ela funciona, mas sem as melhorias das Etapas 1 a 7.

## Tamanho

O `.zip` tem ~190 MB e, extraído, ~440 MB. Quase tudo é o navegador: o Chromium
das análises (~280 MB) e o Playwright, que o controla (~100 MB). É o preço de a
pessoa não precisar instalar nada, e de o aplicativo analisar com o mesmo
navegador do servidor.
