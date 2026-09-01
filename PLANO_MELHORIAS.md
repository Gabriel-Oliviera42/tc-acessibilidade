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

> **Reclassificada em 2026-09-01 de "qualidade" para SEGURANÇA.** Ver 4.1.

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

**Pedido direto do dono do projeto (2026-09-01).** Mostrar o site analisado no painel da direita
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

## Pendência registrada — o site não abre na rede da faculdade

**Relatado pelo dono do projeto em 2026-09-01, adiado por decisão dele mesmo.** Não investigar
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

| Etapa | Status | Data |
|-------|--------|------|
| 0 | **quase completa** — falta só o 0.1 (pinagem do `requirements.txt`) | 2026-09-01 |
| 1 | não iniciada | — |
| 2 | não iniciada | — |
| 3 | não iniciada | — |
| 4 | não iniciada | — |
| 5 | não iniciada | — |
| 6 | não iniciada | — |

### Etapa 0 — o que foi feito (2026-09-01)

**0.2 — `backend/.env.example` criado.** Documenta as 10 variáveis lidas pelo
`core/config.py`, com o efeito de cada uma quando fica vazia. `git check-ignore` confirmou:
`.env` continua ignorado, `.env.example` é versionado.

**0.3 — arquivos mortos removidos.**
- `frontend/src/components/CodePanel.jsx` (0 bytes).
- `frontend/src/components/Sidebar.jsx` (81 linhas) — versão antiga do que hoje são
  `IssueList.jsx` + `AnalysisSummary.jsx`; não era importada por ninguém.
- Dependência órfã `react-resizable-panels` removida do `package.json` (nenhum import no `src/`).
- `frontend/src/components/chat/README.md` **não** foi apagado, mas ganhou um aviso no topo:
  ele documentava 8 arquivos e 3 bibliotecas que nunca existiram (`useChat.js`,
  `chatService.js`, Motion, phosphor-icons...). Continua como desenho de destino, agora
  marcado como proposta.
- `.gitignore`: removida uma linha `a` solta que criava uma regra por acidente; adicionados
  `.venv/` e caches de teste.

**0.4 — suíte de testes criada: 66 testes, 1,3 segundo, sem Docker e sem rede.**

Descoberta que facilitou tudo: **todo o backend importa fora do container**. Deu para testar o
código real, sem stub e sem refatorar nada.

| Arquivo | Cobre |
|---------|-------|
| `tests/test_config.py` | leitura de ambiente, `.env` inválido não derruba o backend, e os valores **congelados** (timeout 45s, recursos bloqueados) |
| `tests/test_validacao_url.py` | o que a validação recusa hoje; formato de erro que o `App.jsx` consome |
| `tests/test_ia.py` | classificação 429/503/404 que comanda o fallback entre modelos |
| `tests/test_contrato_status.py` | formato de `/analisar/status/{id}` que o polling do frontend lê |

Três testes documentam **defeitos conhecidos** de propósito, e falham quando o defeito for
corrigido, com mensagem explicando o que atualizar:
- endereços internos (`localhost`, `redis:6379`, `169.254.169.254`) passam na validação → Etapa 1.1;
- os classificadores de erro da IA procuram `"429"`/`"503"`/`"404"` como substring, então
  `"Falha ao processar 429 bytes"` é lido como estouro de cota → Etapa 5;
- `**extras` pode sobrescrever campo do contrato em `resposta_status`.

Validação da própria suíte: quebrei o código de propósito (removi a chave `error` do erro de
análise, mudei o timeout padrão para 30000) e confirmei que os testes pegam os dois. Código
restaurado, `git diff` vazio.

**Extra não planejado — 11 vulnerabilidades corrigidas.** `npm audit` acusou 8 altas.
Todas resolvidas com `npm audit fix` (compatível, sem `--force`); build e lint continuam
limpos e o hash do CSS gerado não mudou, ou seja, nada visual mudou. Ver o que isso revelou
sobre a Etapa 4.1.

**Bônus — `npm install` virou `npm ci` no `frontend/Dockerfile`**, para o build usar exatamente
o `package-lock.json` em vez de poder resolver versões novas sozinho.

**Observação para a Etapa 4:** o `vite build` produz **1,0 MB de JavaScript num arquivo só**
(348 kB comprimido). O `react-syntax-highlighter` é o suspeito principal. Vale dividir em
pedaços quando a Etapa 4 chegar.

### Etapa 0 — o que falta

**0.1 — pinagem do `requirements.txt`.** Depende de saber quais versões estão rodando **de
verdade** no container do servidor, que é o conjunto comprovadamente funcional. Comando a
rodar na sessão SSH já aberta:

```bash
docker compose exec backend pip freeze
```
