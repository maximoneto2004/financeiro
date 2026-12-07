# CLAUDE.md — Financeiro

Contexto para qualquer sessão do Claude que trabalhe neste repositório. Leia inteiro antes de mexer.

## O que é

Sistema web **local** de finanças pessoais do Máximo (desenvolvedor em Fortaleza, fuso
America/Fortaleza, GMT-3), para substituir o app PR Finance. Roda só no computador dele, com
**custo zero**: nada pago, nenhuma hospedagem, nenhuma API de IA paga. O código é **público** no
GitHub.

Contas: Banco Inter PF, Banco Inter PJ (MEI) e PicPay.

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
- Execução: `python scripts/dev.py` (Windows/macOS/Linux) ou `make dev`. API em 127.0.0.1:8000,
  app em 127.0.0.1:5173 (o Vite faz proxy de `/api`). Nada escuta fora de 127.0.0.1.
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
- Planejadas: metas de patrimônio, metas mensais e reservas, cobranças recorrentes, envios de
  relatório (ver fases).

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
  diário, semanal e mensal, cada um com conteúdo diferente. Por enquanto só deixar a integração
  preparada (config no `.env.example`), sem conectar.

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

1. **Fundação** — estrutura, CLAUDE.md, .gitignore, .env.example, README, backend com migrações e
   seed fictício, frontend conectado à API, comando único. ✅
2. **Sincronização** — cliente Pluggy com testes (fixtures), sync manual ("Sincronizar agora",
   respeitando 24h) e agendada (APScheduler, `SYNC_HOUR`), `sync_runs`, tela de status, aviso de
   autorização expirada, mapeamento de categorias da Pluggy.
3. **Transações** — lista com filtros (período, conta, PF/PJ, categoria, busca), edição de
   categoria (oferece criar regra), notas, marcação/confirmação de transferência interna, detecção
   heurística de transferências.
4. **Dashboard** — mês atual × anterior, por categoria, evolução mensal, PF × PJ, maiores gastos,
   entradas × saídas, **previsão de fechamento do mês**, card do **iFood**.
5. **Regras, orçamentos e metas** — CRUD de regras, recategorização em massa, orçamento mensal por
   categoria com alerta visual, **limite do iFood**, **metas mensais** (gasto máximo, quanto
   guardar, reservas/fundos) e **metas de patrimônio gamificadas** (20k/30k/40k).
6. **Importação e recorrências** — OFX e CSV com prévia e deduplicação; **detecção de assinaturas
   e cobranças recorrentes** com visão de gastos com IA.
7. **Relatórios em PDF** — diário, semanal e mensal (conteúdos diferentes), gerados localmente e
   enviados pelo WhatsApp via UAZAPI quando configurado; histórico de envios.
8. **Opcional** — API do Inter PJ; servidor MCP local somente leitura; categorização com LLM local
   (Ollama) para o que sobrar.

## Segurança (inegociável: o repositório é público)

- Antes de cada commit: nenhum segredo, `.env`, `.db`, extrato, relatório ou dado real versionado
  (`git status` + `git diff --cached --stat`, e procurar por tokens/CPF/CNPJ).
- Prints e exemplos só com dados fictícios.
- Não logar credenciais, tokens nem descrições completas de transações reais.
- Nenhuma telemetria. Chamadas externas só para a Pluggy, a API do Inter (se implementada) e a
  UAZAPI (relatórios, quando configurada).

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

**Próximo passo:** Fase 3 — transações.
