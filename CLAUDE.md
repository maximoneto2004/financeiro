# CLAUDE.md — Hub pessoal (começando por Finanças)

Contexto para qualquer sessão do Claude que trabalhe neste repositório. Leia inteiro antes de mexer.

## O que é

**Hub pessoal local e modular** do Máximo (desenvolvedor em Fortaleza, fuso America/Fortaleza,
GMT-3). Começou como sistema de finanças para substituir o app PR Finance e virou a central da vida
dele, cada área um **módulo**. Desde 2026-12-09 o hub é enxuto por escolha dele: só **Finanças**
(com metas financeiras), **Agenda**, **Tarefas** e **Treino**. Hábitos, alimentação, metas de
vida, documentos e diário foram removidos do código (as tabelas antigas ficam no banco, sem uso).
Não traga esses módulos de volta sem ele pedir. Roda só no computador,
com **custo zero**: nada pago, nenhuma hospedagem; IA paga só se o próprio usuário puser a chave
dele no `.env` (opcional). O código é **público** no GitHub.

**Qualquer pessoa deve conseguir clonar e rodar** (a namorada dele, também dev, vai usar no PC
dela): nada pessoal no código, tudo configurável pelo `.env` (`APP_NAME`, `MODULES`, fuso, contas,
chaves). Virar serviço multiusuário fica para depois; por enquanto é uma instalação por pessoa.

Contas do Máximo no módulo Finanças: Banco Inter PF, Banco Inter PJ (MEI) e PicPay.

## Arquitetura modular

- Backend: `backend/app/` tem o núcleo (`config`, `db`, `clock`, `scheduler`, `core_models`,
  `api/core.py` com `/api/health` que lista os módulos ligados). Cada módulo vive em
  `backend/app/modules/<chave>/` com models, rotas (`/api/<módulo>/...`), jobs agendados e seed,
  e se registra em `app/modules/__init__.py` (`all_modules`). `MODULES=finance,...` liga/desliga.
- Todas as tabelas ficam no mesmo SQLite e nas mesmas migrações Alembic; prefixe as tabelas de
  módulos novos com o nome do módulo (ex.: `training_sets`).
- Frontend: `frontend/src/modules/<chave>/` com páginas e `index.tsx` (rotas do menu);
  registro em `src/modules/registry.ts`. O menu mostra só os módulos que a API diz estarem ligados,
  agrupados em seções (`modules/nav.ts`; cada página pode escolher a seção com `section`).
- Módulos podem ler dados uns dos outros só via serviços Python explícitos (ex.: relatório semanal
  cruzando finanças + treino), nunca acoplando tabelas.

## Como trabalhar aqui

- Você é o responsável técnico: decide a implementação, executa, testa e reporta. Pergunte só
  quando a decisão for do Máximo (escopo, gosto, credenciais) ou quando algo não puder ser desfeito.
- Fale com o Máximo em **português**. Código, nomes, commits e comentários em **inglês**. Interface
  e README em **pt-BR**.
- Execute as fases em ordem. Ao fim de cada uma: o que foi feito, como testar (comandos exatos) e o
  que vem a seguir, curto. **Espere o ok** antes da próxima fase. Atualize a seção "Status" abaixo.
- Rode o sistema e os testes antes de dizer que algo está pronto (`python scripts/check.py`).
- Commits pequenos, Conventional Commits, um commit por etapa que funciona.
- **Não faça push, PR nem crie repositório sem o Máximo pedir.**
- **Nunca peça credenciais no chat.** Ele preenche o `.env` sozinho a partir do `.env.example`.
- Se achar uma escolha melhor que a da stack, proponha em uma linha com o motivo antes de trocar.

## Stack

- Backend (`backend/`): Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, SQLite, Pydantic
  (pydantic-settings), httpx, APScheduler 3.
- Frontend (`frontend/`): React + Vite + TypeScript, Tailwind v4, TanStack Query, Recharts (a partir
  da Fase 4).
- Testes: pytest (Pluggy simulada com fixtures JSON fictícias em `backend/tests/fixtures/`), Vitest.
- Qualidade: ruff + mypy (strict) no Python; eslint + prettier no front. TypeScript fica em 6.x
  porque o typescript-eslint ainda não suporta o TS 7.
- Execução, dois modos (`scripts/dev.py`):
  - **Dev** (`python scripts/dev.py` ou `make dev`): API em 127.0.0.1:8000 com `--reload`
    observando só `app/` e `alembic/` (watchfiles, extra `dev`), app no Vite em 127.0.0.1:5173
    (proxy de `/api`, `APP_BASE_URL` apontado para o Vite). Antes o reloader varria o `.venv`
    com StatReload e gastava ~93% de um núcleo parado.
  - **App** (`python scripts/dev.py --app` ou `make app`, uso diário): um processo só, sem
    reload, em 127.0.0.1:8000 servindo a API e `frontend/dist` (`main.FrontendFiles`, montado por
    último; `/assets/` com cache longo, o resto `no-cache`). `build_frontend()` roda
    `npm run build:app` (só `vite build`) quando `frontend_stamp()` difere de
    `dist/.build-stamp`. `/api/health` devolve `mode` e `code_stamp` (`HUB_RUN_MODE`,
    `HUB_CODE_STAMP`).
  - Nada escuta fora de 127.0.0.1. O `dev.py` derruba instâncias antigas deste projeto nas duas
    portas (no Windows o reloader do uvicorn deixava o worker órfão) e mata a árvore de processos
    ao sair (`taskkill /T /F`).
- Atalho da Área de Trabalho: `pythonw scripts/abrir.py` sobe o modo app oculto se preciso (log
  em `data/logs/dev.log`) e abre http://127.0.0.1:8000 em janela própria
  (`BROWSER_PATH`/`BROWSER_PROFILE` no `.env`). Reinicia o servidor se ele não estiver no modo
  app ou se o `code_stamp` dele não bate com o código no disco (depois de `git pull`).
  Com `--background` só garante o servidor rodando, sem abrir nada: no PC do Máximo existe o
  atalho "Meu Hub (servidor).lnk" em `shell:startup` com `pythonw scripts\abrir.py --background`,
  para as syncs e relatórios agendados rodarem desde o login.
- Checagem completa: `python scripts/check.py` ou `make check`.

## Convenções de dados

- Dinheiro em **centavos inteiros** (`amount_cents`), nunca float. Negativo = saída.
- Datas ISO 8601 no banco/API; exibição `dd/mm/aaaa` e moeda `R$` (ver `frontend/src/lib/format.ts`).
- "Hoje" vem de `app.clock.today()` (fuso das settings), não de `date.today()`.
- Banco em `data/financeiro.db` (ignorado pelo Git). Migrações em `backend/alembic/versions/`.
- Dados fictícios de demonstração têm `external_id` começando com `demo-`
  (`python scripts/dev.py --clear-demo` remove). Só são criados num banco novo.

## Modelo de dados

- `accounts`: id, external_id, institution, name, type (checking/credit_card/savings), owner_type
  (PF/PJ), source (pluggy/inter_api/file/manual), active
- `transactions`: id, external_id (único, deduplica), account_id, date, amount_cents, description,
  raw_description, category_id, provider_category, source, is_internal_transfer, notes, created_at,
  updated_at
- `categories`: id, name, parent_id, color, icon, kind (expense/income/transfer). Árvore padrão em
  `backend/app/defaults.py` (inclui "Assinaturas > IA", "Alimentação > Delivery", "A categorizar",
  "Transferência interna", "Pagamento de fatura").
- `rules`: id, pattern, is_regex, field, category_id, priority, active
- `budgets`: id, category_id, month (AAAA-MM), limit_cents
- `sync_runs`: id, started_at, finished_at, status, items_synced, new_transactions, error
- Também: `recurring_incomes`, `monthly_goals`, `funds`, `fund_movements`, `manual_assets`,
  `net_worth_goals`, `net_worth_snapshots`, `recurring_charges`, `pluggy_items`. Núcleo: `report_runs`.

## Regras de negócio obrigatórias

1. PF e PJ separados em todos os relatórios, com filtro PF / PJ / Tudo (`owner=all|PF|PJ`).
2. Transferências entre contas próprias (PJ → PF, Inter → PicPay…) detectadas por heurística (mesmo
   valor, sinais opostos, datas próximas), marcadas como transferência interna e fora do total de
   gastos. O Máximo confirma ou desfaz na interface.
3. Cartão de crédito: contam as compras, não o pagamento da fatura (categoria de tipo `transfer`).
4. Deduplicação sempre pelo `external_id`. Sincronizar de novo nunca duplica.
5. Categorização em camadas: (a) regra do usuário; (b) categoria da Pluggy mapeada; (c) "A
   categorizar". Ao corrigir a categoria de uma transação, oferecer criar uma regra.
6. Autorização expirada (`USER_AUTHORIZATION_EXPIRED`): aviso claro na interface com instruções.

## Pedidos personalizados do Máximo

- **Metas de patrimônio gamificadas**: 1ª R$ 20 mil, 2ª R$ 30 mil, 3ª R$ 40 mil, com progresso.
- **Sem MEI/DAS/teto**: ele terá contador. Renda esperada ~R$ 20 mil/mês a partir de 2027.
- **Assinaturas**: detecção automática de cobranças recorrentes, com destaque para gastos com IA
  (Claude, ChatGPT etc.) e total mensal/anual.
- **Previsão de fechamento do mês** (projeção de gastos e saldo até o fim do mês).
- **Vigiar o iFood**: limite mensal próprio e alerta.
- **Metas mensais configuráveis**: limite de gastos, quanto guardar no mês, fundos/reservas.
- **Relatórios em PDF pelo WhatsApp via UAZAPI** (escolha dele, substitui Telegram/e-mail):
  diário, semanal e mensal, cada um com conteúdo diferente. O semanal pode cruzar módulos
  (gastos + treinos + alimentação). Preparar a integração (config no `.env.example`).
- **Renda recorrente em dólar**: ele recebe o mesmo valor fixo em USD todo mês. Configurar valor e
  dia previsto (sem cadastro mês a mês), converter para BRL pela **PTAX do Banco Central** (API
  pública e gratuita, olinda.bcb.gov.br), usar na previsão do mês e mostrar o efeito do câmbio.
  Quando a entrada real chega pela sync, casar com a prevista e marcar como recebida.

## Fontes de dados

**Principal: Meu Pluggy (Open Finance).** Grátis para uso pessoal, até 5 conexões. Dados atualizam
1x/24h, sem atualização forçada pela API. Autorização expira em 1 ano (leituras vazias, item em
`USER_AUTHORIZATION_EXPIRED`); ao reautorizar o itemId pode mudar. `GET /v2/items` não funciona
para itens do Meu Pluggy. Fluxo: `POST /auth` (clientId, clientSecret → apiKey), `GET
/accounts?itemId=...`, `GET /transactions?accountId=...` (paginado, filtro de datas).
**Antes de implementar o cliente, leia a doc atual**: https://docs.pluggy.ai/llms.txt e o guia
"Personal use: read your own data with Meu Pluggy". Confirme endpoints, paginação, campos (inclusive
a categoria da Pluggy) e limites. Credenciais no `.env`: `PLUGGY_CLIENT_ID`,
`PLUGGY_CLIENT_SECRET`, `PLUGGY_ITEM_IDS` (vírgula).

**Secundárias (depois):** API Banking do Inter (só PJ; mTLS + OAuth client credentials, escopo
`extrato.read`; só se o PJ não aparecer no Meu Pluggy; ler developers.inter.co antes). Importação
OFX/CSV. Lançamento manual.

## Fases

Finanças (módulo `finance`):

1. **Fundação** ✅ — estrutura, CLAUDE.md, .gitignore, .env.example, README, migrações, seed
   fictício, frontend conectado à API, comando único.
2. **Sincronização** ✅ — cliente Pluggy com fixtures, sync manual (respeitando 24h) e agendada,
   `sync_runs`, tela de status, aviso de autorização expirada, mapeamento de categorias.
3. **Transações** — lista com filtros (período, conta, PF/PJ, categoria, busca), edição de
   categoria (oferece criar regra), notas, confirmação/desfazer de transferência interna, detecção
   heurística de transferências.
4. **Dashboard e previsão** — mês atual × anterior, por categoria, evolução mensal, PF × PJ,
   maiores gastos, entradas × saídas, card do **iFood**, **renda recorrente em USD com PTAX** e
   **previsão de fechamento do mês** com fluxo de caixa projetado.
5. **Regras, orçamentos e metas** — CRUD de regras, recategorização em massa, orçamento mensal por
   categoria com alerta visual, **limite do iFood**, **metas mensais** (gasto máximo, quanto
   guardar, reservas/fundos) e **metas de patrimônio gamificadas** (20k/30k/40k).
6. **Importação e recorrências** — OFX e CSV com prévia e deduplicação; **assinaturas e cobranças
   recorrentes** com visão de gastos com IA (mensal/anual).
7. **Relatórios em PDF** — diário, semanal e mensal (conteúdos diferentes), gerados localmente e
   enviados pelo WhatsApp via UAZAPI quando configurado; histórico de envios.
8. **Opcional** — API do Inter PJ; servidor MCP local somente leitura; categorização com LLM local
   (Ollama) para o que sobrar.

Módulos seguintes do hub (depois das fases de finanças, nesta ordem):

9. **Treino** (`training`) — exercícios, treinos/sessões, séries com carga, reps e RPE; evolução
   por exercício (gráfico de carga e volume), **recordes pessoais** e gamificação (sequências,
   medalhas, metas de carga).
10. ~~Alimentação por áudio~~ (removido em 2026-12-09).
11. **Agenda** (`agenda`) — Google Calendar via OAuth do próprio usuário (credenciais no `.env`),
    visão do dia/semana no hub e no relatório.
12. **Tarefas** (`tasks`). Hábitos, metas de vida, documentos e diário foram feitos e depois
    removidos (2026-12-09).
13. **Painel "Hoje"** — página inicial do hub cruzando módulos; relatório semanal no WhatsApp
    juntando tudo.
14. **Depois**: serviço multiusuário (login, dados por usuário) se fizer sentido.

## Segurança (inegociável: o repositório é público)

- Antes de cada commit: nenhum segredo, `.env`, `.db`, extrato, relatório ou dado real versionado
  (`git status` + `git diff --cached --stat`, e procurar por tokens/CPF/CNPJ).
- Prints e exemplos só com dados fictícios.
- Não logar credenciais, tokens nem descrições completas de transações reais.
- Nenhuma telemetria. Chamadas externas só para serviços que o usuário configurou: Pluggy, API do
  Inter (se implementada), UAZAPI (relatórios), PTAX do Banco Central (câmbio, pública), Google
  Calendar (agenda) e, se houver chave no `.env`, Claude/OpenAI. Sem chave, a IA é local (Ollama).
- Dados de saúde (treino, alimentação, áudio) ficam só no banco local; áudios não são guardados
  depois de transcritos, a menos que o usuário peça.

## Fase 0 — Setup do Meu Pluggy (o Máximo faz, você guia)

Enquanto ele não tiver credenciais, siga com fixtures fictícias.

1. Criar conta em https://meu.pluggy.ai e conectar, um por um: Inter (PF), Inter Empresas (PJ) e
   PicPay, autorizando todos os tipos de dado e o prazo máximo.
2. Conferir contas e cartões. Se o Inter PJ não aparecer, o PJ vai para a API do Inter (Fase 8).
3. Dashboard da Pluggy (mesmo e-mail do Meu Pluggy) → Applications → criar aplicação → Client ID →
   gerar Client Secret (aparece uma vez).
4. Na aplicação → Demo → Connect Account → conector **MeuPluggy** (não o banco nem o Sandbox) →
   entrar com a conta do Meu Pluggy e autorizar.
5. Copiar o itemId em Connected Items.
6. Preencher o `.env`. Se os menus mudaram, consultar a doc da Pluggy.

## Status

O Máximo deu **autonomia total** (2026-12-07): seguir as fases em sequência sem esperar ok, fazer
push da branch de trabalho ao fechar cada fase (nunca na `main` sem pedido) e só avisar no fim.

**Fase 1 ✅** Fundação (backend, frontend, `scripts/dev.py`, `scripts/check.py`, seed demo).

**Fase 2 ✅** Sincronização com o Meu Pluggy.
- `app/pluggy/client.py`: `POST /auth` (apiKey reaproveitada ~100 min, renova em 401),
  `GET /items/{id}`, `GET /accounts` (paginado), `GET /v2/transactions` (cursor `next`/`after`),
  espera `RateLimit-Reset` no 429. Conferido na doc em 2026-12-07.
- Sinal do valor vem do `type` (DEBIT = saída). No cartão a Pluggy manda compras positivas.
- `app/sync.py`: upsert por `external_id`; reconcilia itens reautorizados por `providerId` e contas
  por número; remove pendentes que viraram outro id; nunca sobrescreve categoria editada
  (`category_source=user`); PF/PJ pelo CPF/CNPJ (`owner_locked` quando o usuário corrige);
  limpa os dados demo na primeira sync real; botão pula se a Pluggy não tem dados novos.
- `app/categorize.py`: regras do usuário → categoria da Pluggy mapeada → "A categorizar".
  Regras padrão (IA e iFood) semeadas uma vez (`app_meta.default_rules_seeded`).
- `app/scheduler.py`: diária às `SYNC_HOUR` + sync de recuperação 60 s após subir se a última
  passou de 24 h. Tabela `pluggy_items` guarda status/expiração; a UI mostra aviso de renovação.
- Frontend: menu lateral, página Sincronização, avisos de autorização expirada/vencendo.
- Teste manual sem credenciais: `tests/pluggy_fake.py` simula a API a partir das fixtures.

**Reorganização em hub modular ✅** (2026-12-07): finanças movido para `app/modules/finance`
(API em `/api/finance/...`), registro de módulos, `MODULES`/`APP_NAME` no `.env`, frontend por
módulos, `scripts/abrir.py`, `dev.py` libera portas presas. Sync: se `GET /items/{id}` der 404
(acontece com itens do Meu Pluggy), segue direto para `GET /accounts?itemId=`; erro por item fica
em `pluggy_items.last_error` e aparece na tela.

**Fase 3 ✅** Transações.
- `GET /api/finance/transactions` com filtros (período, conta, PF/PJ, categoria com filhas,
  "a categorizar", busca em descrição/nota, internas incluir/esconder/só/a conferir, entradas ou
  saídas) e totais de entradas/gastos que já excluem transferências e pagamento de fatura.
- `PATCH` de categoria (vira `category_source=user` e devolve sugestão de regra a partir da
  descrição), notas e transferência interna; categoria em massa.
- `transfers.py`: pares com mesmo valor, sinais opostos, contas diferentes (sem cartão) e até 3
  dias; `internal_status` auto → confirmed/rejected (rejeitado nunca volta). Roda após cada sync.
- Regras: CRUD em `/api/finance/rules`, prévia, aplicar ao criar, recategorizar tudo.
- Frontend: página Transações com filtros, edição inline, notas, seleção em massa, sugestão de
  regra e painel de transferências a conferir.

**Fase 4 ✅** Painel e previsão (`insights.py`, `dashboard_api.py`, `fx.py`).
- `GET /api/finance/dashboard?month=&owner=`: mês × anterior, categorias (nível de cima, com mês
  anterior), 12 meses, PF × PJ, maiores gastos, card do delivery/iFood (limite = orçamento da
  categoria Alimentação › Delivery), previsão e rendas recorrentes.
- Previsão: ritmo diário = mistura do ritmo do mês (peso dias decorridos/dias do mês) com a média
  diária dos 3 meses anteriores; renda prevista ainda não recebida entra no dia esperado.
- Renda recorrente (`recurring_incomes`, CRUD em `/api/finance/recurring-incomes`): USD convertido
  pela PTAX venda (BCB Olinda, cache de 6 h em `app_meta`, usa a última salva se offline). A
  entrada real é casada automaticamente (±20% do valor, de 5 dias antes a 7 depois, mesmo PF/PJ,
  texto opcional) e mostra o câmbio efetivo.
- O sandbox da nuvem não acessa olinda.bcb.gov.br: o formato foi implementado pela documentação e
  testado com mock; confirmar no PC.

**Fase 5 ✅** Orçamentos e metas (`goals.py`, `goals_api.py`, migração 0006).
- Orçamento mensal por categoria (`budgets`): o limite vale para os meses seguintes até mudar;
  categoria-mãe soma as filhas; status ok / atenção (≥ 80%) / estourado. O card do iFood usa o
  orçamento de Alimentação › Delivery.
- Meta mensal (`monthly_goals`): gasto máximo e quanto guardar, com progresso.
- Fundos/reservas (`funds` + `fund_movements`), bens manuais (`manual_assets`).
- Patrimônio = saldos das contas (Pluggy) + bens manuais − cartões; snapshot diário após a sync;
  metas gamificadas 20k/30k/40k semeadas uma vez, com data de conquista.
- Frontend: páginas Orçamentos, Metas e Regras.

**Correções do teste real ✅** horários com fuso (`app.db.UTCDateTime` em todas as colunas de
data/hora), checagens sem novidade fora do histórico, transferências avulsas (marcadas pelo banco
sem par) no painel de conferência, desfazer tira a categoria "Transferência interna", instituição
definida por item (`item_institution`), nomes editados travados (`labels_locked`), reserva não
aceita retirada maior que o saldo.

**Fase 6 ✅** Importação e assinaturas (`importer.py`, `recurring.py`, `import_api.py`).
- OFX (1.x e 2.x, parser próprio) e CSV (acha o cabeçalho, `;` ou `,`, valor BR ou US, coluna
  única ou débito/crédito, mapeamento editável). `external_id` determinístico (`ofx-<conta>-<FITID>`
  ou `csv-<hash>` com contador para linhas idênticas); "talvez repetida" quando a conta já tem o
  mesmo valor em ±2 dias com descrição parecida (ex.: veio pela Pluggy). Opção de inverter sinais.
- Contas manuais (`POST /accounts`), lançamento manual e exclusão de não sincronizadas.
- Assinaturas: agrupa saídas por estabelecimento normalizado, cadência semanal/mensal/anual
  (≥ 75% dos intervalos), valores ±30% (±10% no semanal); IA pela categoria ou pelos padrões das
  regras padrão; totais mês/ano e só IA; renomear/ignorar em `recurring_charges`.
- Frontend: páginas Assinaturas e Importar.

**Correção de parcelas e assinaturas ✅** (`installment_dates` em `sync.py`, migração 0009):
parcelas que a Pluggy manda todas na data da compra (as futuras como pendentes) vão para n-1 meses
depois; `provider_date`, `installment_number/total` guardados; a sync do cartão não corta em hoje;
releitura completa única (`app_meta.finance_full_resync_v1`). Assinaturas: chave por marca
(`BRANDS` em `recurring.py`), sem prefixo de adquirente nem cidade; marcas conhecidas e a categoria
Assinaturas aceitam "3 dos últimos 4 meses" e faixas de preço; IA sempre listada mês a mês.

**Fase 7 ✅** Relatórios em PDF (`app/reports/`, núcleo do hub, migração 0010).
- Cada módulo contribui com `Module.report_sections(session, ctx) -> list[Section]` usando os
  blocos de `reports/blocks.py` (Metrics, Bars, Table, Progress, Note); `reports/pdf.py` desenha
  com fpdf2 (fontes nativas Latin-1, `clean()` troca símbolos fora disso).
- Diário (dia, movimentações, ritmo, alertas, iFood), semanal (categorias, maiores gastos,
  cobranças da próxima semana), mensal (visão geral, PF × PJ, orçamentos, delivery, renda em USD,
  assinaturas e IA, patrimônio e metas, maiores gastos). Mensal no dia 1 cobre o mês anterior.
- PDFs em `data/reports/`, histórico em `report_runs`; envio por `reports/whatsapp.py` (UAZAPI
  `POST /send/media`, header `token`, documento em data URI base64; conferido na doc pública
  em 2026-12-07, confirmar com a instância dele). Agendamento em `reports/jobs.py` pelas
  `REPORT_*` do `.env`.
- API `/api/reports` (histórico, `POST /{kind}`, `/preview/{kind}`, `/{id}/pdf`); página Hub ›
  Relatórios (módulo de frontend `hub`, sempre ligado).

**Correções de fatura ✅** pagamento de fatura na conta corrente detectado pela descrição
(`categorize.is_bill_payment`), mesmo quando o banco manda como "Transfers"; nunca entra em par de
transferência; correções únicas no seed (`rules.apply_category_fixes`, chaves
`finance_bill_payment_fix_v1/v2` em `app_meta`). Assinaturas: faixas de preço que se sucedem no
tempo viram uma cobrança (troca de plano). Relatório mensal recortado pelo mês do relatório.

**Fase 8 ✅** Integrações opcionais.
- `app/ai.py`: `complete_json()` com Ollama local (padrão, `/api/chat` com `format`), Claude
  (SDK `anthropic`, saída em JSON schema) ou OpenAI (httpx), escolhido por `AI_PROVIDER`.
  `GET /api/ai/status`. Finanças: `POST /api/finance/ai/suggest-categories` e `/accept`
  (aceitar vira `category_source=user`); UI em Transações com "Só A categorizar".
- `finance/inter.py`: API Banking do Inter PJ (mTLS + OAuth `extrato.read`,
  `/banking/v2/extrato/completo` paginado em janelas de 89 dias), conta `inter-pj`;
  `GET/POST /api/finance/sync/inter`, roda junto da sync diária. Nomes de campos e o header
  `x-conta-corrente` vieram da doc pública: confirmar com a conta real.
- `app/mcp_server.py`: servidor MCP local somente leitura (`python -m app.mcp_server`, extra
  `mcp`), ferramentas de resumo, transações, orçamentos, assinaturas e patrimônio.

**Treino ✅** (`app/modules/training`, migração 0011, telas em `src/modules/training`).
- Tabelas `training_exercises`, `training_workouts`, `training_sets` (carga em gramas inteiras,
  RPE x10, aquecimento fora do volume e dos recordes), `training_goals`.
- `stats.py`: 1RM estimado (Epley, até 12 reps), histórico por exercício, recordes (carga, 1RM,
  volume; peso do corpo sem carga = mais repetições; o primeiro treino é a base), sequência de
  semanas batendo a meta semanal (`app_meta.training_weekly_target`, padrão 3; a semana em curso
  não quebra), medalhas por treinos, recordes, sequência e toneladas, metas de carga.
- API `/api/training/...`; salvar treino devolve os recordes novos. Catálogo de 26 exercícios
  semeado uma vez; treinos demo (`demo=true`) somem no primeiro treino real.
- Relatórios: diário (treino do dia), semanal e mensal (treinos, volume, recordes, sequência).

**Agenda ✅** (`app/modules/agenda`, migração 0013, tela em `src/modules/agenda`).
- `google.py`: OAuth de app instalado (cliente "App para computador", redirect loopback
  `API_BASE_URL/api/agenda/oauth/callback`, PKCE S256, `state` em `app_meta`), escopo
  `calendar.readonly`, tokens em `app_meta.agenda_google_token` (nunca em log); refresh
  automático, `invalid_grant` desconecta e a tela pede para conectar de novo.
- `sync.py`: lista de agendas (as ocultas no Google começam desmarcadas) e eventos de 14 dias atrás
  a 90 à frente (`singleEvents=true`), recriados a cada sync (job a cada `AGENDA_SYNC_MINUTES`).
  Evento de dia inteiro: `end.date` exclusivo vira `end_date` inclusivo.
- Relatórios: diário mostra a agenda de amanhã; semanal, a próxima semana (nada se não conectada).
- `ics.py` (recomendado, sem Google Cloud): `GOOGLE_CALENDAR_ICS_URLS` com o "endereço secreto
  iCal" de cada agenda; `IcsClient` imita o `CalendarClient` (mesmo `sync_agenda`), expande
  recorrências com `recurring-ical-events`, horário "flutuante" vira fuso local; agenda guardada
  por hash do link (`ics:<sha256>`), link nunca em log, erro ou banco. Se houver link, ele vence
  o OAuth (`sync.source`).

**Página Hoje ✅**: módulo `hub` vem primeiro no menu e `#/hoje` é a página inicial; cada módulo
de frontend exporta `today` (cartões em `<módulo>/TodayCard.tsx`) e cada cartão busca os próprios
dados (nenhum acoplamento no backend). Relatórios semanal/mensal abrem com "Destaques": as
`Metric(..., highlight=True)` de cada módulo (`reports/service._with_highlights`, só com 2+
módulos).

**Painel consolidado e gráficos ✅** (`finance/analysis.py`, `GET /api/finance/analysis`):
todas as contas juntas via `insights.base_query` (sem transferências internas nem fatura); no mês
atual conta só até hoje (`insights.counted_end`, também no PF × PJ e nas metas do mês) e mostra à
parte o que tem data futura. Origens das entradas (`income_source`, crédito em cartão = estorno,
`OWNER_NAMES` = "Do próprio titular"), quem mandou (`counterparty`/`payer_name`: sem documento,
pessoas abreviadas), gastos por categoria com filhas, por conta, calendário, dia da semana (12
semanas), lugares (`_merchant`: marcas do dia a dia em `_EVERYDAY`, fora da detecção de
assinaturas; `tidy_company`), tendência de 6 meses e observações. Frontend: `Tabs`,
`Collapsible` (estado em localStorage via `lib/storage.ts`), `ExpandableRow`,
`components/charts.tsx` (`Donut` com legenda-tabela e container query, `FlowChart` sankey,
`SpendingCalendar`), `lib/chartTheme.ts` (paleta validada, rampa azul, `foldSlices`,
`paddedDomain`). Mesmo padrão em Treino (séries por grupo muscular), Assinaturas e Metas.

**Relatórios elaborados ✅**: página 128 × 228 mm (celular); blocos novos `Columns`, `Donut`,
`Grid`, `Score`; `Metric.score` (0–100) por módulo e `Note.alert`. `service._overview` monta Nota
(média das áreas vs período anterior, `previous_period`), Atenção (até 3 alertas, ruins primeiro)
e Destaques. Finanças: semanal com colunas diárias vs média de 8 semanas, "pode gastar por dia",
categorias que subiram; mensal com 12 meses vs média de 6, roscas, maiores altas/quedas, ritmo
até a próxima meta de patrimônio e cobranças do próximo mês. Treino com treinos por semana
(módulo some se nunca usado).

**Hub enxuto ✅** (2026-12-09, migração 0018): a pedido do Máximo ficaram só `finance`, `agenda`,
`tasks` e `training`. Os módulos `habits`, `nutrition`, `goals`, `documents` e `journal` saíram do
código (e o extra `audio`, `DOCUMENTS_DIR`, `TRANSCRIBE_*`, `WHISPER_MODEL`); as tabelas deles
continuam no banco, intactas e sem uso. A lista de tarefas virou o módulo `tasks`
(`/api/tasks`, tabela `tasks_items`, renomeada de `habits_tasks`; rota `#/tarefas`).
`MODULES` antigo com `habits` liga `tasks`. Metas = só financeiras (Finanças › Metas: patrimônio
20k/30k/40k, quanto guardar no mês, reservas), com o cartão "Metas de dinheiro" no Hoje.

**Menu e Hoje reorganizados ✅** (2026-12-14, pedido do Máximo): o menu é por **seções**, não por
módulo (`modules/nav.ts`, `ModulePage.section`): Hoje, Finanças, Agenda (Calendário, Próximos
dias e Tarefas do módulo `tasks`), Treino e Ajustes no rodapé (Relatórios, Sincronização,
Importar, Regras). Seções abrem e fecham (`hub:nav:closed` no localStorage; a seção da página
aberta nunca fecha). Filtros de cabeçalho no `Layout`: `ownerFilter` e `monthFilter` (mês
guardado no `App`, `PageContext.month`); o Painel de Finanças não tem mais barra própria, só
abas e gráficos. Hoje (`hub/TodayPage.tsx`) compõe três cartões fixos: gastos do dia
(`GET /api/finance/day`, rosca por categoria de cima), afazeres do dia (`agenda/DayPlan.tsx`:
eventos + tarefas do dia e atrasadas, criar tarefa) e treino do dia. `agenda/CalendarPage.tsx`:
mês em grade seg→dom (`calendar.ts`), eventos e tarefas por dia, painel do dia escolhido.

**Moeda estrangeira e Wise ✅** (2026-12-22, migrações 0019 e 0020): `amount_cents` e
`balance_cents` são sempre BRL; `currency` + `original_amount_cents` (transação) e
`currency` + `balance_original_cents` (conta) guardam o valor na outra moeda. Na Pluggy,
`amount` vem na moeda da transação e `amountInAccountCurrency` na da conta (compra em USD no
cartão BRL usa o valor cobrado pelo banco). Conta em outra moeda converte pela PTAX do dia
(`fx.RateBook`, cache `finance.fx.daily.<MOEDA>` em `app_meta`). Wise (`finance/wise.py`,
`Source.WISE_API`): o Meu Pluggy não cobre conta Wise CNPJ, então lê pela API com token
somente leitura (`WISE_API_TOKEN`): `/v2/profiles`, saldos v4 (uma conta por moeda,
`wise-<perfil>-<moeda>`) e `/v1/profiles/{id}/activities` (extrato dá 403 para contas do
Brasil). Envio em USD para banco no Brasil usa o valor real em BRL da atividade, para parear
com o Pix recebido; conversão entre saldos vira duas pernas internas. Job a cada
`WISE_SYNC_HOURS` (padrão 3) e cartão em Ajustes › Sincronização.

**Notas fiscais ✅** (2026-12-22, migrações 0021 e 0022): Finanças › Notas fiscais
(`finance/invoices.py`, `/api/finance/invoices`) agrupa de segunda a domingo o que entrou na Wise
(sem transferências internas, conversões nem pendentes), a partir da semana do primeiro uso
(`app_meta.finance.invoices.start`, editável na tela). O estado fica por recebimento
(`invoice_receipts`: dispensado, nota emitida, enviado ao contador), então um recebimento atrasado
reabre a semana. O hub só organiza e lembra: não emite nota nem envia nada ao contador. Cada semana
vira uma tarefa com prazo na segunda seguinte, por `tasks/linked.py` (`tasks_items.source_key` e
`link`); concluir a tarefa marca a semana e vice-versa (`Module.on_linked_task`). Tarefas ligadas
não se editam nem apagam à mão. Quem muda recebimentos deve chamar `invoices.refresh_tasks`.
Recebimentos de contas fora do hub entram à mão (`invoice_manual_receipts`, fora de `transactions`
para não virar renda em dobro) e trazem a semana inteira, mesmo anterior ao início. Os dados de quem
paga (`invoice_payers`, chave `payer_key`: nome sem "LLC" etc.) seguem os campos obrigatórios do
tomador no exterior no emissor nacional da NFS-e; `accountantText` (`finance/invoices.ts`) monta a
mensagem completa para o contador. Dados reais só no banco local.

**Próximo passo:** testar tudo no PC; depois, ideias do item 14 (multiusuário) ou o que o
Máximo pedir.

## Pendências do Máximo

Coisas que só ele pode fazer; o sistema segue funcionando sem elas.

- **Inter PJ** não apareceu no Meu Pluggy: tentar conectar de novo; enquanto isso dá para criar a
  conta em Finanças › Importar e importar o OFX do Inter PJ; ou usar a API do Inter (Fase 8,
  precisa do certificado da conta PJ).
- **Seu nome em `OWNER_NAMES`** (`.env`): separa como "Do próprio titular" os Pix que vêm de
  você mesmo (por exemplo, da conta PJ ainda não conectada).
- **Renda em USD**: cadastrar valor e dia em Finanças › Painel (renda recorrente).
- **UAZAPI** (relatórios no WhatsApp): preencher `UAZAPI_BASE_URL`, `UAZAPI_TOKEN`,
  `WHATSAPP_REPORT_NUMBER` no `.env`.
- **Google Agenda**: copiar o "Endereço secreto no formato iCal" de cada agenda para
  `GOOGLE_CALENDAR_ICS_URLS` no `.env` (passo a passo na tela Agenda); OAuth é alternativa.
- **IA**: instalar o Ollama e rodar `ollama pull qwen2.5:7b` (grátis), ou pôr a chave do
  Claude/OpenAI no `.env`.
- **Inter PJ pela API** (se não voltar no Meu Pluggy): criar a integração no app Inter Empresas
  com "Consultar extrato", baixar o certificado e preencher `INTER_*`.
- **Orçamentos e metas**: definir os limites reais (iFood, gasto do mês, quanto guardar).
