# Hub pessoal (Financeiro)

Uma central pessoal que roda **só no seu computador**, organizada em módulos. O primeiro é
**Finanças**: junta as contas bancárias (via Open Finance, pelo [Meu Pluggy](https://meu.pluggy.ai)),
categoriza os gastos, separa pessoa física (PF) de pessoa jurídica (PJ) e mostra para onde o
dinheiro está indo. Depois vêm Treino, Alimentação (registro por áudio), Agenda, hábitos e mais.

Qualquer pessoa pode clonar e usar: nada pessoal fica no código, tudo é configurado no `.env`, e
você liga só os módulos que quiser (`MODULES=finance`).

## Por que local?

Por opção de **custo zero**: nada de hospedagem, serviços pagos ou APIs de IA pagas. Os dados
ficam num banco SQLite na sua máquina e o servidor escuta apenas em `127.0.0.1`.

## Módulo Finanças: o que faz (e vai fazer)

- Sincroniza contas e transações pelo Meu Pluggy (Open Finance), uma vez por dia.
- Separa PF e PJ em todos os relatórios, com filtro PF / PJ / Tudo.
- Detecta transferências entre suas próprias contas e não conta como gasto.
- No cartão de crédito, conta as compras e não o pagamento da fatura.
- Categoriza em camadas: suas regras, a categoria do banco, ou "A categorizar".
- Dashboard, orçamento por categoria, previsão de fechamento do mês e limite para delivery.
- Metas de patrimônio e metas mensais (quanto gastar, quanto guardar, reservas).
- Detecção de assinaturas e cobranças recorrentes, com destaque para ferramentas de IA.
- Renda recorrente em dólar convertida pela cotação PTAX do Banco Central.
- Importação de OFX/CSV e relatórios em PDF (diário, semanal e mensal) enviados pelo WhatsApp.

## Próximos módulos

- **Treino**: séries, cargas e repetições, evolução por exercício e recordes pessoais.
- **Alimentação**: conte o seu dia por áudio; a transcrição e a interpretação rodam localmente
  (Whisper + Ollama), com os nutrientes da tabela TACO. Chave de IA paga é opcional.
- **Agenda** (Google Calendar), tarefas e hábitos, metas de vida, documentos e vencimentos, diário.

O andamento está em [`CLAUDE.md`](CLAUDE.md#status).

## Requisitos

- Python 3.12 ou mais novo
- Node.js 20 ou mais novo

## Como rodar

```bash
python scripts/dev.py
```

Na primeira vez ele cria o ambiente virtual, instala as dependências, cria o banco e coloca
**dados fictícios** para você ver a interface funcionando. Depois abra:

- App: http://127.0.0.1:5173
- API (documentação interativa): http://127.0.0.1:8000/docs

Outros comandos:

| Comando | O que faz |
| --- | --- |
| `python scripts/dev.py --no-demo` | Primeira execução sem dados fictícios |
| `python scripts/dev.py --clear-demo` | Apaga os dados fictícios e sobe o sistema |
| `python scripts/dev.py --setup` | Só instala, migra e popula, sem subir |
| `python scripts/check.py` | Lint, tipos e testes do backend e do frontend |

Quem tem `make` pode usar `make dev`, `make setup` e `make check`.

### Atalho na Área de Trabalho (Windows)

Crie um atalho para `pythonw.exe C:\caminho\do\projeto\scripts\abrir.py`. Ele sobe o sistema
em segundo plano (se ainda não estiver rodando) e abre o app numa janela própria do Chrome/Edge.

## Configuração

Copie `.env.example` para `.env` e preencha. O `.env` nunca é versionado.

## Estrutura

```
backend/    API em FastAPI, SQLAlchemy, Alembic e SQLite (app/modules/<módulo>)
frontend/   React, Vite, TypeScript e Tailwind (src/modules/<módulo>)
scripts/    dev.py (sobe tudo), check.py (qualidade) e abrir.py (atalho)
data/       banco local (ignorado pelo Git)
```

## Privacidade

- Nenhuma telemetria. O sistema só fala com os serviços que você configurar: Pluggy, o seu serviço
  de WhatsApp para relatórios, a cotação pública do Banco Central e, se quiser, Google Agenda e
  uma IA paga com a sua chave.
- Exemplos e prints deste repositório usam apenas dados fictícios.
