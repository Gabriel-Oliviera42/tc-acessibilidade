# Plano de Melhorias — AcessiLab

Documento de trabalho do **chat de melhorias** (chat #3 do fluxo da seção 53 do `contexto.md`).

Regras que este plano segue, vindas do `AGENTS.md`:

- mudanças pequenas, testáveis e explicáveis;
- não refatorar tudo de uma vez;
- preservar o fluxo principal antes de melhorar detalhes;
- cada mudança registra: **o que**, **por quê**, **risco**, **como testar**, **como reverter**.

---

## AVISO IMPORTANTE ANTES DE COMEÇAR

Os três documentos acadêmicos já finalizados (`academico/`) contêm **números reais medidos**
com o comportamento atual do analisador: 13 sites, contagens de violações, o timeout real de
45s do `uol.com.br`, o bloqueio anti-bot do `itau.com.br`, a comparação com o WAVE.

Consequência prática: **não podemos mudar a semântica da análise** sem invalidar o artigo e o TC.

Ficam **congelados** enquanto os documentos não forem re-medidos:

- `ANALYSIS_TIMEOUT_MS` (45000)
- `wait_until="load"` no `page.goto`
- `BLOCKED_RESOURCE_TYPES` (image, media, font, websocket)
- o user-agent enviado
- a lista de regras do AxeCore (hoje é o padrão)

Tudo neste plano foi desenhado para **adicionar proteção e robustez em volta** desse núcleo,
sem alterar o resultado da análise de um site público qualquer.

---

## Etapa 0 — Rede de segurança (fazer antes de tudo)

Objetivo: poder mudar as coisas sem medo de quebrar a aplicação uma semana antes da banca.

| # | Item | Por quê |
|---|------|---------|
| 0.1 | Fixar versões no `requirements.txt` | Hoje está sem versão nenhuma (`fastapi`, `playwright`, `celery`...). Qualquer `docker compose build` no servidor pode baixar uma versão nova e incompatível — e quebrar em cima da apresentação. É o risco mais barato de eliminar e o mais caro de ignorar. |
| 0.2 | Criar `backend/.env.example` | Não existe. Hoje só o `core/config.py` sabe quais variáveis existem. Se o `.env` do servidor se perder, ninguém sabe reconstruir. |
| 0.3 | Apagar arquivos mortos do frontend | `CodePanel.jsx` está **vazio (0 linhas)** e `Sidebar.jsx` (81 linhas) **não é importado por ninguém**. Confirmado por busca. Já previsto na seção 43 do `contexto.md`. |
| 0.4 | Testes mínimos (`pytest`) das funções puras | Validação de URL, montagem de erro, classificação de erro da IA. Não precisa de Docker nem de rede. É o que permite mexer no resto com segurança. |

- **Risco:** baixíssimo. Nada disso muda comportamento em produção.
- **Como testar:** `docker compose build` continua funcionando; `npm run build` no frontend continua funcionando.
- **Como reverter:** `git revert` do commit da etapa.

---

## Etapa 1 — Segurança

### 1.1 Proteção contra SSRF *(prioridade máxima)*

**O que:** hoje `POST /analisar` aceita qualquer URL e o Playwright abre ela **de dentro da rede
da faculdade**. Isso permite que qualquer pessoa na internet use o AcessiLab como sonda para:

- `http://localhost:8000` — a própria API
- `http://redis:6379` — o Redis interno (que a seção 49 diz explicitamente para não expor)
- `http://169.254.169.254` — endpoints de metadados de nuvem
- `http://10.x.x.x` / `192.168.x.x` — qualquer máquina da rede interna da UNIFENAS

**Por quê:** é o único furo do projeto que pode causar problema **para terceiros** (a faculdade),
não só para a aplicação. Já está registrado como pendência na seção 49 do `contexto.md`.

**Como:** antes de abrir o navegador —
1. exigir esquema `http`/`https` (já existe);
2. resolver o DNS do domínio e **rejeitar** IPs privados, loopback, link-local e reservados;
3. permitir só as portas 80/443 (e as padrão);
4. repetir a checagem em cada redirecionamento (via `page.on("request")` ou checando a URL final).

**Risco:** médio — um bug aqui bloqueia sites legítimos. Mitigação: testar com todos os 13 sites
já usados no artigo e confirmar que nenhum passa a ser recusado.

**Como reverter:** a validação fica isolada num módulo próprio (`core/url_guard.py`); reverter é
remover uma chamada.

### 1.2 Limite de uso (rate limit)

**O que:** limitar requisições por IP em `/analisar` e `/chat`, e limitar o tamanho da fila.

**Por quê:** o site está numa porta pública (`8081`). Hoje um script simples pode:
- disparar centenas de análises → cada uma abre um Chromium → derruba o servidor da faculdade;
- disparar centenas de mensagens no `/chat` → **queima a cota da chave Gemini** (que é sua, pessoal).

**Risco:** baixo, desde que o limite seja generoso (ex.: 10 análises / 10 min por IP). Precisa
respeitar o `X-Real-IP` que o Nginx já envia, senão todo mundo vira um IP só.

### 1.3 Limites de entrada

`mensagem` no `/chat` e `url` no `/analisar` não têm limite de tamanho. Um POST de 5 MB de texto
vai direto para o Gemini. Corrige-se com `max_length` no Pydantic — 3 linhas.

### 1.4 CORS explícito

`CORS_ORIGINS` tem default `*` com `allow_methods=["*"]`. Como tudo passa pelo Nginx na mesma
origem, isso pode ser fechado sem perder nada.

### 1.5 Não devolver detalhe técnico ao navegador

`montar_erro_analise` coloca `detalhe_tecnico` (string crua da exceção) no JSON que vai para o
frontend. Ninguém exibe, mas está no payload. Contradiz o `AGENTS.md`
("detalhes técnicos devem aparecer nos logs"). Fica só no log.

---

## Etapa 2 — Estabilidade

### 2.1 Limite de tempo nas tarefas Celery

**O que:** `soft_time_limit` / `time_limit` na task, e `worker_max_tasks_per_child`.

**Por quê:** o worker roda com `--concurrency=2`. Se duas análises travarem (Chromium pendurado,
site que nunca termina de carregar), **a fila inteira congela para sempre** e só um restart
resolve. Hoje não existe nenhum limite acima do timeout do `page.goto` — e o timeout do `goto`
não cobre o AxeCore nem o `page.content()`.

E o `max_tasks_per_child` recicla o processo a cada N análises: Chromium vaza memória, e num
servidor compartilhado isso importa.

### 2.2 `/analisar` sobreviver ao Redis fora do ar

Hoje `tarefa_analisar_site.delay(url)` sem `try/except`. Redis fora → exceção não tratada → HTTP
500 → o usuário vê "Erro ao conectar com o servidor Python". A seção 48 já lista isso como risco
com "mitigação futura". Vira `503` com mensagem amigável.

### 2.3 Fechar o navegador em `finally`

`browser.close()` aparece em vários caminhos, mas se o erro acontecer entre eles (ex.: em
`page.title()`), a limpeza depende do `async with` do Playwright. Um `try/finally` explícito
elimina a dúvida e o risco de Chromium zumbi comendo RAM do servidor.

### 2.4 MongoDB — três problemas reais

1. **Fork-safety:** `MongoClient` é criado no `import` de `database.py`, e o Celery com pool
   *prefork* **duplica esse processo**. A documentação do PyMongo diz explicitamente que o cliente
   não é seguro para `fork`. É a explicação mais provável para travamentos intermitentes.
2. **Conexão só na inicialização:** `get_database()` chama `client.server_info()` no import. Se o
   Atlas estiver instável naquele exato segundo, `db` vira `None` **para sempre** — sem histórico
   e sem cache até alguém reiniciar o container. O PyMongo já sabe reconectar sozinho; o
   `server_info()` no import justamente atrapalha isso.
3. **Chamadas síncronas dentro de código async:** `colecao_cache_ia.find_one(...)` roda dentro de
   `gerar_resposta_chat`, que é `async`. Isso **trava o event loop do FastAPI** durante a ida e
   volta até o Atlas — todas as outras requisições esperam.

Além disso: sem índice em `cache_ia.mensagem` (varredura completa que cresce sem parar) e sem TTL.

### 2.5 Endpoint `/health`

Reporta Redis, Mongo e worker. Serve para o `healthcheck` do Docker Compose, para diagnosticar o
servidor da faculdade sem SSH — e é ótimo de mostrar na banca.

### 2.6 Docker Compose

`healthcheck` nos serviços, limite de memória no worker (o serviço que pode derrubar o servidor),
e `depends_on` com condição em vez de só ordem.

---

## Etapa 3 — Fila, status e feedback

### 3.1 Progresso de verdade

Hoje `tasks.py` dispara os três `update_state` **em sequência, sem trabalho no meio**: "preparando"
e "executando" acontecem no mesmo milissegundo, e "finalizando" só aparece depois que a análise
já acabou. Na prática o usuário vê uma mensagem congelada durante 40 segundos.

Correção: passar um *callback* de progresso para `executar_analise_completa`, que já tem os pontos
naturais marcados nos logs — `iniciando_navegador`, `carregando_pagina`, `executando_axe`,
`montando_relatorio`. Era exatamente a visão da seção 23 do `contexto.md` (item 3 do backlog).

### 3.2 Consertar o *polling* do frontend

Dois bugs reais no `App.jsx`:

- **Laço infinito:** `while (!finalizado)` sem limite. Se o worker morrer, o estado fica `PENDING`
  para sempre e a interface roda em círculos indefinidamente, batendo no servidor a cada 2s.
- **Corrida entre análises:** clicar "Analisar" de novo enquanto a primeira roda cria um **segundo
  laço**, e os dois escrevem no mesmo estado. O resultado que aparece é o que chegar por último —
  pode ser o da URL antiga.

Correção: `AbortController` + número máximo de tentativas + intervalo progressivo.

---

## Etapa 4 — Produção de verdade

> **Reclassificada em 2026-09-02 de "qualidade" para SEGURANÇA.** Ver 4.1.

### 4.1 Parar de servir o site pelo servidor de desenvolvimento

**Hoje o servidor da faculdade roda `npm run dev` (Vite dev server) e `uvicorn --reload`.**

Isso significa, em produção:
- JavaScript não minificado e código-fonte completo exposto ao público;
- WebSocket de *hot reload* aberto para a internet;
- o backend reiniciando sozinho a cada mudança de arquivo;
- páginas mais pesadas e mais lentas do que precisariam ser.

O Vite dev server não foi feito para ser exposto — a documentação dele diz isso.

**Descoberta da Etapa 0 que muda o peso deste item.** O `npm audit` acusou 11
vulnerabilidades (8 altas) nas dependências instaladas, e três delas eram do próprio Vite:

- *Vite Vulnerable to Arbitrary File Read via Vite Dev Server WebSocket* (alta)
- *Vite: `server.fs.deny` bypassed with queries* (alta)
- *Vite Vulnerable to Path Traversal in Optimized Deps `.map` Handling* (alta)

Normalmente essas três seriam de baixo impacto real, porque afetam só o servidor de
desenvolvimento — que quase ninguém expõe. **Neste projeto o servidor de desenvolvimento é o que
está publicado na porta 8081.** Ou seja: era leitura arbitrária de arquivo, exposta à internet,
no servidor da faculdade.

As 11 foram corrigidas na Etapa 0 (`npm audit fix`, tudo compatível, zero quebra). Mas isso é
remendo: enquanto o `npm run dev` for o que atende o público, a próxima CVE do dev server volta
a valer. **A correção de verdade continua sendo servir arquivos estáticos.**

**Correção:** `Dockerfile` do frontend em dois estágios (`npm run build` → Nginx servindo os
arquivos estáticos), e um `docker-compose.prod.yml` sem os *bind mounts* de código e sem
`--reload`. O ambiente de desenvolvimento local continua exatamente como está.

**Risco:** médio-alto — é a mudança que mais mexe no deploy. Por isso fica numa etapa própria,
sozinha, e **não** perto da data da apresentação. Reverter = usar o compose antigo.

### 4.2 Nginx

`gzip`, cabeçalhos de segurança, `client_max_body_size`, e decidir se `/docs` continua público
(é bom para demonstrar na banca — provavelmente sim, mas de forma consciente).

---

## Etapa 5 — IA

### 5.1 Fallback dinâmico de modelo *(item 1 do backlog, seção 56)*

Se todos os modelos do `.env` falharem, consultar `client.models.list()` como último recurso e
registrar aviso. Só ativa quando o caminho normal já falhou por completo — risco baixo, e evita
que o diferencial do produto pare sem aviso.

### 5.2 Cache com índice e expiração

Índice em `mensagem` + TTL. Hoje o cache cresce indefinidamente e a busca é varredura completa.

### 5.3 Erro da IA nunca derruba a análise

Já é assim na prática (fluxos separados), mas vale garantir por teste.

---

## Etapa 6 — Frontend e a acessibilidade da própria ferramenta

### 6.1 A ferramenta precisa passar no próprio teste *(alto valor para a banca)*

Uma ferramenta de auditoria de acessibilidade que falha na própria auditoria é o primeiro lugar
onde a banca vai cutucar. Pontos já identificados:

- `alert('Por favor, digite uma URL primeiro!')` — `alert` nativo, sem associação com o campo.
  Vira erro em texto, ligado ao input por `aria-describedby` e `aria-invalid`.
- O chat abre sem mover o foco, e as mensagens novas não são anunciadas (`role="log"`).
- Falta link "pular para o conteúdo".
- Estado de carregamento não é anunciado de forma confiável.

**Entrega:** rodar o AcessiLab **no próprio AcessiLab** e chegar a zero violações. Isso vira um
resultado real, verificável e citável nos documentos acadêmicos.

### 6.2 Modo escuro *(item 2 do backlog, seção 56)*

Toggle no `AppHeader`, classe `dark` do Tailwind, `localStorage`, default por
`prefers-color-scheme`. **Depois** do 6.1 — senão é preciso auditar o contraste duas vezes.

---

## Etapa 7 — Painel do site analisado com os problemas marcados

**Pedido direto do dono do projeto (2026-09-02).** Mostrar o site analisado no painel da direita
e, como o WAVE faz, desenhar marcações em volta dos elementos com problema. O painel inteiro
deve abrir e fechar.

Explicação em linguagem simples: `ENTENDA_AS_MELHORIAS.html`, Parte 6.

### 7.1 Por que `iframe` está descartado

Dois motivos independentes — resolver um não resolve o outro:

1. **A maioria dos sites recusa ser embutida**, via `X-Frame-Options` ou a diretiva
   `frame-ancestors` do CSP. Já registrado na seção 37 do `contexto.md`.
2. **A política de mesma origem impede desenhar dentro do iframe.** Mesmo que o site aceitasse
   ser embutido, o JavaScript da nossa página não pode tocar no conteúdo dele. Ou seja, a parte
   principal do pedido — marcar os elementos — seria impossível.

### 7.2 Abordagem escolhida: captura de tela + sobreposição

O worker já tem a página aberta num navegador real. Depois do AxeCore rodar:

1. tirar screenshot de página inteira;
2. para cada `node` de violação, usar o seletor CSS que o Axe já devolve em `nodes[].target`
   para localizar o elemento e ler sua caixa em **coordenadas de documento**
   (`getBoundingClientRect()` somado a `scrollX`/`scrollY`) — é o sistema de coordenadas que
   bate com o screenshot de página inteira;
3. devolver a imagem e a lista de retângulos.

O frontend desenha os retângulos por cima da imagem, coloridos por gravidade. Sem CORS, sem
`X-Frame-Options`, funciona com qualquer site.

### 7.3 Conflito com os recursos bloqueados — e como resolver sem quebrar os documentos

`BLOCKED_RESOURCE_TYPES` bloqueia `image` e `font` durante a análise. Um screenshot tirado
nesse estado sai sem imagens e com as fontes erradas — inútil como referência visual.

**Não podemos simplesmente desbloquear:** o bloqueio afeta como a página é renderizada, e regras
do AxeCore que dependem de renderização (`color-contrast`, por exemplo) mudariam de resultado.
Isso invalidaria os números publicados. Ver o aviso no topo deste arquivo.

**Solução:** tirar o screenshot numa **segunda passada**, depois do AxeCore já ter rodado e o
resultado já estar calculado, com os recursos liberados. A análise permanece byte a byte a mesma;
o screenshot é um extra que não a influencia.

Custo: alguns segundos a mais, e **somente quando o painel estiver habilitado**.

### 7.4 Cuidados de implementação

- **Peso do payload:** screenshot de página longa passa fácil de 5 MB. **Não pode ir no
  resultado da task** — o backend de resultado é o Redis, e isso estouraria a memória dele.
  Guardar à parte e servir por endpoint próprio (`/analisar/{ticket_id}/captura`).
- **Memória:** limitar altura máxima da captura; o servidor é compartilhado e o worker já roda
  até dois Chromium.
- **Limpeza:** capturas precisam de expiração, senão o disco enche em silêncio.
- **Elementos sem caixa:** parte das violações é de elementos invisíveis ou de estrutura
  (`html-has-lang`, campo oculto). Não têm retângulo para desenhar. A lista continua sendo a
  fonte completa, e a interface precisa dizer isso explicitamente — senão parece que sumiu erro.
- **Estado do painel:** aberto/fechado persistido em `localStorage`; **fechado por padrão** na
  primeira visita, para quem só quer o relatório não pagar o custo da captura.

### 7.5 Fases

| Fase | Entrega |
|------|---------|
| **A** | Painel abre/fecha, mostra a captura e os retângulos coloridos por gravidade |
| **B** | Ligação nos dois sentidos: clicar no erro destaca o retângulo, clicar no retângulo abre o erro |

**Pré-requisito:** a Fase A precisa da Camada 2 (Docker) do `COMO_TESTAR.md` para ser validada de
verdade — envolve worker, Playwright e tráfego de imagem entre containers.

---

### 7.6 Redesenho do painel, a pedido do dono do projeto

A primeira versão do painel do site foi rejeitada: *"da forma que fez não ficou
muito bom"*. O pedido foi específico — o relatório à esquerda, o site à direita,
os dois **dividindo o espaço**, com uma barra que se puxa para o lado, um
tamanho mínimo de cada lado, e o destaque dos problemas feito **"com mais
carinho"**.

**A divisória.** Uma barra arrastável entre os dois lados, com o mouse e com as
setas do teclado (`Home` e `End` fecham um lado inteiro). Cada lado segura em
300px; continuar puxando abaixo de 150px fecha aquele lado, e a barra fica
vermelha antes de soltar, para ninguém fechar sem querer. Um lado fechado volta
pela aba que aparece na borda. A divisão escolhida é lembrada entre visitas.

**A divisória é o zoom.** A foto sempre ocupa a largura disponível, então mover
a barra muda o tamanho dela — fechar o relatório dá a tela inteira ao site e a
foto chega ao tamanho real sozinha. Por isso não há botões de zoom: seriam um
segundo jeito de fazer a mesma coisa. Decisão confirmada pelo dono do projeto
(*"não vai precisar de botões como você falou"*).

**Começa com o relatório inteiro.** A captura da página pesa. Abrindo com o
painel do site fechado, ela termina de baixar enquanto a pessoa lê a lista — e
quando ela abre, já está pronta. O conteúdo do lado fechado continua no
documento, com largura zero, justamente para isso; `inert` o tira da navegação
por teclado enquanto está invisível.

**As marcações, refeitas.** A versão anterior desenhava os 33 contornos ao mesmo
tempo e eles sumiam no meio das cores do próprio site. Agora:

- cada problema tem uma **etiqueta numerada**, na cor da gravidade, e o número é
  o mesmo do item na lista (a ordenação subiu para o `App.jsx` justamente para
  os dois nunca discordarem);
- a etiqueta fica **acima** do elemento, nunca por cima — muitos problemas estão
  em ícones de 18x12px, e a etiqueta é maior que isso;
- ao escolher um problema, um **holofote**: a página escurece em volta dele e o
  elemento continua no claro. É uma sombra de 9999px num retângulo vazio, que só
  pinta o que está *fora*. O buraco tem folga e tamanho mínimo, senão não
  ilumina nada num ícone pequeno;
- os outros problemas viram **bolinhas sem número**.

Esse último ponto veio da auditoria, não do desenho. A primeira tentativa foi
deixá-los numerados e apagados (`opacity: 0.3`), e o AxeCore mediu o preço:
número branco desbotado sobre etiqueta desbotada dá **2,91:1** de contraste,
quando o mínimo é 4,5:1. Texto ilegível não é discreto, é só ilegível.

**Conferido:** zero violações em **seis telas x dois temas** (a tela nova, "um
problema destacado", entrou para a auditoria), lint limpo, build de produção
gerado, os 217 testes do backend passando e os oito casos ruins de uso
aprovados pela interface.


### 7.7 Segunda rodada de ajustes, depois do dono do projeto usar

Com o painel na mão, apareceram oito coisas. Todas atendidas.

**Duas faixas de texto saíram.** "Do mais grave para o menos grave..." e "Foto
da página no momento da análise" ocupavam uma linha de altura em toda tela para
dizer o que a própria tela já mostra. A faixa da foto virou condicional: só
aparece quando há aviso de verdade (problemas sem posição, ou página cortada).

**O painel ficou mais alto** — de `100vh-15rem` para `100vh-6rem` — e abrir um
lado agora rola a página até o painel. Antes, quem estava no fim do relatório e
abria a foto continuava no fim do relatório, com a foto acima da linha de visão.

**Fechar arrastando funciona sem soltar.** A distância entre "travou no mínimo"
e "fechou" era de 150px, e nesse trecho nada acontecia — parecia que só a aba
fechava. Agora são 60px, e a barra fica vermelha o caminho inteiro.

Isso expôs um defeito sério: fechar arrastando **desmonta a própria barra**, e
com ela o `onPointerUp`. O arrasto nunca terminava. O efeito não aparecia na
hora e estragava a página depois — cursor de redimensionar preso, nenhum texto
selecionável, animações desligadas. Corrigido ouvindo `pointerup` no `window`,
que continua funcionando depois que a barra deixa de existir.

**Abrir e fechar ganharam animação** (220ms), feita só com CSS. O `visibility:
hidden` do lado fechado é adiado pelo tempo exato da animação, com
`visibility 0s linear 220ms` — assim o conteúdo some de verdade (teclado e
leitor de tela) sem sumir antes da animação acabar. A primeira tentativa
guardava isso num estado com `setTimeout`, e o lint do React reclamou com razão:
mudar estado dentro de efeito provoca renderização em cascata.

**Só a etiqueta recebe clique.** O retângulo inteiro era o botão, e problemas
aninhados ficavam inalcançáveis — o retângulo do elemento maior cobria o do
menor e o clique parava sempre no maior. Agora o retângulo é
`pointer-events: none` e quem clica é a etiqueta. As etiquetas também se
empilham por tamanho: o elemento menor fica por cima, para o alvo dele nunca
ficar embaixo do maior.

**O holofote ficou justo.** A folga caiu de 10px para 5px e o mínimo de 40px
para 24px: num ícone pequeno com a foto reduzida, o halo antigo era várias vezes
maior que o elemento e parecia que o holofote errava o alvo.

**Clicar numa etiqueta agora informa.** Uma faixa no rodapé do painel mostra o
número, o nome da regra e o HTML do elemento. Fica no rodapé, e não colada ao
elemento, justamente por causa do tamanho: um balão junto de um ícone de 18x12px
não teria onde caber, e junto de um cabeçalho de página inteira ficaria perdido.
No rodapé o mesmo desenho serve para os dois — e não cobre a parte da foto que
a pessoa acabou de mandar iluminar.

**Os marcadores da WCAG viraram texto legível.** A tela mostrava `WCAG2A` e
`WCAG244` crus. Agora são "WCAG 2.0 A" e "Critério 2.4.4". E o vazio virou
informação: as regras sem nenhum critério recebem "Boa prática", porque o
AxeCore separa as regras em duas famílias — violação de critério da norma, e
recomendação própria dele. Não mostrar nada parecia defeito da nossa tela.


## Etapa 8 — Aplicativo para Windows

**Pedido do dono do projeto (2026-10-20).** Um aplicativo que se baixa pelo site e
roda a análise no computador da própria pessoa. Decisões dele:

- o aplicativo **entra no TCC** (Material e Métodos, monografia e apresentação);
- a **IA continua no servidor**: a chave do Gemini nunca vai dentro do aplicativo;
- **analisar os próprios sites é o mais importante** — nas palavras dele, *"quero
  que seja possível a pessoa testar os próprios sites"*;
- o repositório continua público, e o download fica no GitHub.

### 8.1 Por que um aplicativo, se já existe o site

O site só alcança o que está publicado na internet — e recusa `localhost` de
propósito (Etapa 1.1). Só que o público do AcessiLab são estudantes começando a
fazer sites, e o site deles mora no próprio computador enquanto é construído:
num `http://localhost:5500` do Live Server, ou num `index.html` aberto com dois
cliques. Hoje, para analisar, a pessoa precisaria publicar antes. O aplicativo
analisa antes de publicar, que é quando corrigir é mais barato.

No aplicativo isso é seguro: o computador que abre a página é o da própria
pessoa, e ela já consegue abrir esses endereços no navegador dela. O perigo da
Etapa 1.1 era um visitante qualquer usar **o servidor da faculdade** para
espiar a rede da faculdade — e o servidor continua recusando, exatamente como
antes.

### 8.2 Como

O aplicativo é o mesmo AcessiLab, empacotado:

- o backend roda no modo sem fila que o `rodar_local.ps1` já usa, e entrega
  também a tela (o mesmo `frontend/dist` do servidor), tudo num endereço só;
- uma janela própria (o motor do Edge que já vem no Windows) mostra essa tela;
  fechar a janela fecha o programa;
- o Chromium das análises vai dentro do pacote: a pessoa não instala nada;
- `/chat` repassa a pergunta ao servidor do AcessiLab. Sem internet, só a IA
  para; a análise continua.

Tudo que muda de comportamento fica atrás de um único interruptor,
`MODO_APLICATIVO`, que só o lançador do aplicativo liga:

| No aplicativo | Por quê |
|---|---|
| aceita `localhost`, rede local e arquivos `.html` do computador | é o motivo de o aplicativo existir |
| sem limite de uso | o processador é da própria pessoa |
| `/chat` vai para o servidor | a chave da IA não sai do servidor |
| só atende pedidos endereçados a `127.0.0.1` | impede que um site malicioso aberto no navegador da pessoa use o aplicativo dela |

### 8.3 Risco

- **Para o servidor: nenhum novo.** Com o interruptor desligado, o código faz o
  que fazia. A única mudança visível lá é a mensagem de recusa de `localhost`,
  que passa a indicar o aplicativo.
- **Para os números do TCC: nenhum.** O analisador (timeout, `wait_until`,
  recursos bloqueados, user-agent, regras) não muda. O aplicativo precisa usar
  as mesmas versões de biblioteca do servidor — mais um motivo para o
  `pip freeze` do item 0.1.
- **Do pacote em si:** o Windows avisa ("O Windows protegeu o computador") ao
  abrir um programa baixado sem assinatura digital paga. Funciona em "Mais
  informações → Executar assim mesmo". A página de download precisa dizer isso.

### 8.4 Como testar

- testes automáticos novos para cada linha da tabela acima, e os antigos
  continuando a passar — em especial os de SSRF, que provam que o servidor
  continua recusando `localhost`;
- abrir o `.exe` e analisar um site público, um `localhost` e um `.html` local;
- **num computador sem nada instalado** (Windows Sandbox ou PC de outra pessoa):
  é o único teste que prova que o pacote não depende do que existe nesta máquina.

### 8.5 Como reverter

O aplicativo é uma pasta nova (`desktop/`) e um interruptor desligado por
padrão. Reverter é apagar a pasta; o servidor nunca liga o interruptor.


## Pendência registrada — o site não abre na rede da faculdade

**Relatado pelo dono do projeto em 2026-09-02, adiado por decisão dele mesmo.** Não investigar
agora.

Hipótese principal, para quando chegar a hora: o AcessiLab é publicado na porta **8081**, que não
é porta padrão de HTTP. Redes institucionais costumam bloquear portas fora do padrão na saída.
O sintoma bate: funciona de casa e do celular, não funciona no wi-fi da instituição.

Como confirmar depois: testar o mesmo endereço no 4G do celular e no wi-fi da faculdade; se só o
wi-fi falhar, é bloqueio de rede e não código. Saídas possíveis: pedir liberação ao setor de TI,
ou publicar também numa porta padrão.

Observação: a porta `8081` é obrigatória segundo o `AGENTS.md`, então qualquer mudança aqui
precisa de decisão do dono do projeto.

---

## Ordem recomendada

```text
Etapa 0  → rede de segurança         (sem risco, habilita todo o resto)
Etapa 1  → segurança                 (SSRF primeiro: único furo que afeta terceiros)
Etapa 2  → estabilidade              (o que trava o servidor hoje)
Etapa 3  → fila e status             (o que o usuário percebe)
Etapa 7  → painel do site marcado    (pedido do dono; precisa de Docker para validar)
Etapa 5  → IA                        (independente, pode entrar em paralelo)
Etapa 6  → frontend e acessibilidade (valor direto para a banca)
Etapa 4  → produção                  (mudou de "qualidade" para segurança — ver 4.1)
```

Duas observações sobre a ordem:

- A **Etapa 7** entra depois da 2 e da 3 de propósito. Ela mexe justamente no worker e no
  Playwright, que são o que as etapas 2 e 3 estabilizam. Construir o painel sobre uma fila que
  ainda pode congelar seria construir sobre areia.
- A **Etapa 4** era para ser a última só por conforto. Depois do que o `npm audit` revelou
  (ver 4.1), ela virou item de segurança. Continua sendo a de maior risco de deploy, mas não
  pode mais ser tratada como opcional.

---

## Registro de execução

Tudo abaixo está em branches empilhadas, uma por etapa, cada uma contendo as
anteriores. A `main` continua intocada.

| Etapa | Status | O que entregou |
|-------|--------|----------------|
| 0 | **feita** (menos 0.1) | 217 testes, `.env.example`, limpeza, `verificar.ps1`, 11 vulnerabilidades corrigidas |
| 1 | **feita** | proteção contra SSRF, limite de uso, limites de entrada, CORS, detalhe técnico fora da resposta |
| 2 | **feita** | limites de tempo da tarefa, navegador em `finally`, MongoDB seguro para fork, `/health`, healthchecks |
| 3 | **feita** | progresso real, fim do laço infinito, fim da corrida entre análises |
| 4 | **feita, não verificada** | build de produção, `docker-compose.prod.yml`, Nginx com compressão e cabeçalhos |
| 5 | **feita** | fallback dinâmico de modelo, classificação de erro estruturada |
| 6 | **feita** | zero violações nas seis telas x dois temas + quatro checagens de teclado |
| 7 | **feita** | painel do site com os problemas marcados, ligação nos dois sentidos, critérios WCAG |
| 7.6 | **feita** | painel dividido com barra arrastável, lados que fecham e abrem, marcações refeitas com holofote |
| 7.7 | **feita** | ajustes depois do uso: painel mais alto, fecha arrastando, clique só na etiqueta, WCAG legível |
| 7.8 | **feita** | rosto do assistente, marca com o pingo animado, checagem de movimento reduzido |
| 8 | **feita, falta testar em PC limpo** | aplicativo para Windows: analisa `localhost` e `.html` locais, IA pelo servidor, `.zip` de 188 MB com autoteste — ver `desktop/LEIA-ME.md` |

### O que falta, e por quê

**Etapa 8 — três pendências.** (1) Testar o `.zip` num Windows sem nada
instalado (Área Restrita do Windows, passo a passo no `desktop/LEIA-ME.md`).
(2) A página e o botão de download no site: é mudança visual, então espera o
alinhamento com o dono do projeto. (3) Montar de novo depois do item 0.1,
abaixo: hoje o aplicativo instala a versão mais nova de cada biblioteca, e
precisa usar as do servidor.

**0.1 — pinar o `requirements.txt`.** Depende de saber quais versões estão
rodando no servidor, que é o conjunto comprovadamente funcional. Comando:

```bash
docker compose exec backend pip freeze
```

**Etapa 4 — nunca executada.** Os containers de produção não foram testados:
não há Docker nesta máquina. Verificado foi o conteúdo que eles servem — o
build gera 3 arquivos sem código-fonte legível, e o site montado passa nas
cinco telas da auditoria. O primeiro `up` de produção deve ser tratado como
teste, longe da data da apresentação.

**Três casos de "Qualidade Esperada" só no servidor**, porque dependem da fila
de verdade: fila com outras análises na frente, site pesado demais, e timeout
numa análise longa. Os outros oito são conferidos automaticamente por
`scripts/conferir_casos_dificeis.py`.

### Ferramentas criadas no caminho

| Script | Para quê |
|--------|----------|
| `scripts/verificar.ps1` | um comando: ambiente, 217 testes, lint e build |
| `scripts/rodar_local.ps1` | abre o AcessiLab na máquina, sem Docker |
| `scripts/parar_local.ps1` | fecha o que ficou nas portas 8000 e 5173 |
| `PARA_O_SERVIDOR.md` | o que falta para o deploy, na ordem, com os comandos |
| `scripts/auditar_a_si_mesmo.py` | roda o AxeCore no próprio AcessiLab, nas seis telas e nos dois temas |
| `scripts/conferir_casos_dificeis.py` | percorre a lista de "Qualidade Esperada" do `AGENTS.md` pela interface |
| `scripts/gerar_pdf.py` | gera o PDF do documento explicativo |
| `.vscode/` | depurar, testar e rodar tarefas direto pelo editor |
