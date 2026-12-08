# Hub pessoal (Financeiro)

Uma central pessoal que roda **só no seu computador**, organizada em módulos. O primeiro é
**Finanças**: junta as contas bancárias (via Open Finance, pelo [Meu Pluggy](https://meu.pluggy.ai)),
categoriza os gastos, separa pessoa física (PF) de pessoa jurídica (PJ) e mostra para onde o
dinheiro está indo. Além dele: Treino, Alimentação (registro por áudio), Agenda, Hábitos e
tarefas, Metas de vida, Documentos e vencimentos e Diário, tudo reunido na página **Hoje**.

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
- Painel em abas (Resumo, Entradas, Gastos, Padrões, Previsão) com todas as contas juntas, sem o
  dinheiro que você move entre contas suas: roscas de origem das entradas e de destino dos gastos
  (clique numa categoria para ver as subcategorias), fluxo entradas → categorias → sobrou,
  calendário de gastos, gasto por dia da semana, lugares onde mais gastou e observações
  automáticas. Os cards abrem e fecham pela seta e lembram como você deixou.
- Pix vindos de você mesmo (por exemplo, da conta PJ ainda não conectada) aparecem separados se
  você puser seu nome em `OWNER_NAMES` no `.env`.
- Orçamento por categoria, previsão de fechamento do mês e limite para delivery.
- Metas de patrimônio e metas mensais (quanto gastar, quanto guardar, reservas).
- Detecção de assinaturas e cobranças recorrentes, com destaque para ferramentas de IA.
- Renda recorrente em dólar convertida pela cotação PTAX do Banco Central.
- Importação de OFX/CSV e relatórios em PDF (diário, semanal e mensal) enviados pelo WhatsApp.
- Sugestão de categorias por IA para o que sobrou em "A categorizar" (você aceita uma a uma).
- Leitura direta do extrato do Inter PJ pela API do banco, se ele não aparecer no Meu Pluggy.

## Módulo Treino

- Registre treinos com séries, carga, repetições, RPE e aquecimento; repita o último treino com um
  clique.
- Evolução por exercício (carga máxima e 1RM estimado), recordes pessoais comemorados ao salvar,
  metas de carga, sequência de semanas batendo a meta e medalhas.

## Módulo Alimentação

- Conte o que comeu por áudio (ou digitando): a transcrição roda no seu computador (Whisper) e a
  IA separa alimentos, quantidades e refeições; os nutrientes vêm da tabela **TACO**
  (NEPA/UNICAMP) com as medidas caseiras do IBGE. Você confere e ajusta tudo antes de salvar.
- Totais do dia contra metas de calorias e macros, histórico de 30 dias e alimentos próprios
  (whey, barras, receitas). O áudio nunca é guardado.

Para gravar áudio, instale o Whisper local uma vez (baixa um modelo de ~500 MB na primeira
transcrição): `backend/.venv/Scripts/pip install -e "backend[audio]"` no Windows, ou
`backend/.venv/bin/pip install -e "backend[audio]"` no macOS/Linux. Para interpretar, use o
Ollama (veja "IA") ou uma chave de IA paga. Sem nada disso, ainda dá para buscar e lançar
alimentos à mão.

## Módulo Agenda

Mostra os próximos 14 dias do seu Google Agenda (somente leitura) e coloca a agenda de amanhã no
relatório diário e a da próxima semana no semanal.

**Jeito simples (recomendado):** no Google Agenda, abra Configurações, clique na agenda, vá em
"Integrar agenda" e copie o **Endereço secreto no formato iCal**. Cole em
`GOOGLE_CALENDAR_ICS_URLS` no `.env` (várias agendas separadas por vírgula) e reinicie. O link é
um segredo (dá leitura a quem tiver): fica só no `.env` e nunca vai para os logs. O Google pode
levar algumas horas para refletir mudanças nesse link.

**Alternativa (OAuth):** crie no Google Cloud Console um projeto com a Google Calendar API, uma
tela de permissão OAuth (Externo, publicada) e um ID do cliente OAuth do tipo **App para
computador**; ponha `GOOGLE_CLIENT_ID` e `GOOGLE_CLIENT_SECRET` no `.env` e clique em "Conectar
com o Google" em Agenda. Os dois passo a passos também aparecem na tela.

## Módulo Hábitos e tarefas

Hábitos diários ou só em alguns dias da semana, de marcar ou de contar (ex.: 8 copos de água),
com sequência atual, melhor sequência, aproveitamento dos últimos 30 dias e um mapa dos últimos
3 meses (dá para marcar dias que passaram). Tarefas com prazo e prioridade, separadas em
atrasadas, com prazo e sem prazo. O relatório diário mostra o que foi cumprido e as tarefas que
vencem; o semanal e o mensal, o aproveitamento de cada hábito.

## Módulo Metas de vida

Metas por área (saúde, carreira, viagem…) medidas por **etapas**, por **número** (de 3 km para
10 km, de 90 kg para 80 kg) ou feitas de uma vez. Com prazo, o app compara o progresso com o
esperado para hoje e diz se você está adiantado, no ritmo ou atrasado. Completar a última etapa
ou chegar ao número conclui a meta sozinho.

## Módulo Documentos e vencimentos

CNH, passaporte, garantias, seguros e contratos com data de validade, quantos dias antes avisar,
onde está guardado e um anexo opcional (PDF ou foto, guardado em `data/documents`). O relatório
diário lembra nos dias certos (no primeiro aviso, 30, 15, 7, 3 e 1 dia antes e semanalmente
depois de vencido); o semanal e o mensal listam o que vence nas próximas semanas.

## Módulo Diário

Uma entrada por dia com humor, energia, texto livre e tags, uma pergunta do dia para inspirar,
busca, gráfico de humor, humor por dia da semana e "neste dia" (o que você escreveu há 1 mês,
6 meses, 1 ano). Os relatórios mostram só o humor médio e quantos dias você escreveu, nunca o
texto.

## Página Hoje

A página inicial junta um cartão por módulo ligado: dinheiro do mês e previsão, agenda do dia,
hábitos para marcar, tarefas que vencem, treinos da semana, calorias do dia, metas que precisam
de atenção, documentos vencendo e o humor do dia.

## Relatórios

Os PDFs têm páginas no formato de celular, para ler direto no WhatsApp. O semanal e o mensal
abrem com uma **nota de 0 a 100** (média das áreas, comparada com o período anterior), até 3
alertas e os **destaques** de cada módulo. Depois vêm gráficos: gasto de cada dia contra a média
de 8 semanas, 12 meses contra a média de 6, roscas de entradas e gastos, categorias que mais
subiram e caíram, grade dos hábitos na semana, calorias por dia contra a meta, treinos por
semana, quando a próxima meta de patrimônio deve chegar e as cobranças do próximo mês.

O andamento está em [`CLAUDE.md`](CLAUDE.md#status).

## Requisitos

- Python 3.12 ou mais novo
- Node.js 20 ou mais novo

## Como rodar

Há dois modos. Para o **uso do dia a dia**:

```bash
python scripts/dev.py --app
```

Sobe um único processo leve em http://127.0.0.1:8000, que serve a API e o app já gerado (sem
Vite nem Node rodando, sem recarga automática). O app é gerado de novo sozinho quando o código do
frontend muda, por exemplo depois de um `git pull`.

Para **desenvolver** (recarrega a API e a tela a cada alteração):

```bash
python scripts/dev.py
```

- App: http://127.0.0.1:5173 (Vite, com recarga instantânea)
- API (documentação interativa): http://127.0.0.1:8000/docs

Na primeira vez qualquer um dos dois cria o ambiente virtual, instala as dependências, cria o
banco e coloca **dados fictícios** para você ver a interface funcionando. Um modo derruba o outro
se ele estiver rodando.

Outros comandos:

| Comando | O que faz |
| --- | --- |
| `python scripts/dev.py --no-demo` | Primeira execução sem dados fictícios |
| `python scripts/dev.py --clear-demo` | Apaga os dados fictícios e sobe o sistema |
| `python scripts/dev.py --setup` | Só instala, migra e popula, sem subir |
| `python scripts/check.py` | Lint, tipos e testes do backend e do frontend |

Quem tem `make` pode usar `make app`, `make dev`, `make setup` e `make check`.

### Atalho na Área de Trabalho (Windows)

Crie um atalho para `pythonw.exe C:\caminho\do\projeto\scripts\abrir.py`. Ele sobe o sistema
no modo do dia a dia em segundo plano (se ainda não estiver rodando) e abre o app
(http://127.0.0.1:8000) numa janela própria do Chrome/Edge. Se o código mudou desde que o
servidor subiu (depois de um `git pull`), ele reinicia o servidor antes de abrir.

### Iniciar junto com o Windows

Para a sincronização diária e os relatórios no WhatsApp rodarem mesmo sem você abrir o app,
aperte Win+R, digite `shell:startup` e, na pasta que abrir, crie um atalho para
`pythonw.exe C:\caminho\do\projeto\scripts\abrir.py --background`. Com `--background` ele só
sobe o servidor em segundo plano, sem abrir janela.

## Configuração

Copie `.env.example` para `.env` e preencha. O `.env` nunca é versionado.

### IA (opcional)

Sem configurar nada, o sistema tenta o **Ollama**, que roda no seu computador e é grátis:
instale em https://ollama.com, rode `ollama pull qwen2.5:7b` e deixe-o aberto. Em
Finanças › Transações, marque "Só A categorizar" e use **Sugerir categorias**. Se preferir uma IA
paga, ponha `ANTHROPIC_API_KEY` (Claude) ou `OPENAI_API_KEY` + `OPENAI_MODEL` no `.env`.

### Inter PJ pela API do banco (opcional)

No app Inter Empresas, crie uma integração com a permissão "Consultar extrato" e baixe o
certificado. Preencha `INTER_CLIENT_ID`, `INTER_CLIENT_SECRET`, `INTER_CERT_PATH`,
`INTER_KEY_PATH` e `INTER_ACCOUNT_NUMBER`. A conta "Inter · Conta PJ" aparece em Finanças e o
extrato é lido junto com a sincronização diária (ou pelo botão em Sincronização).

### Servidor MCP (assistente de IA lendo seus dados)

`backend/app/mcp_server.py` é um servidor MCP **local e somente leitura**: um assistente como o
Claude Desktop ou o Claude Code pode consultar resumo do mês, transações, orçamentos, assinaturas
e patrimônio, sem conseguir alterar nada. Nada fica exposto na rede. Para o Claude Desktop,
adicione em `claude_desktop_config.json` (ajuste o caminho; no macOS/Linux use
`backend/.venv/bin/python`):

```json
{
  "mcpServers": {
    "meu-hub": {
      "command": "C:\\caminho\\do\\projeto\\backend\\.venv\\Scripts\\python.exe",
      "args": ["-m", "app.mcp_server"]
    }
  }
}
```

No Claude Code: `claude mcp add meu-hub -- <python do venv> -m app.mcp_server`.

## Estrutura

```
backend/    API em FastAPI, SQLAlchemy, Alembic e SQLite (app/modules/<módulo>)
frontend/   React, Vite, TypeScript e Tailwind (src/modules/<módulo>)
scripts/    dev.py (sobe tudo; --app = modo do dia a dia), check.py (qualidade) e abrir.py (atalho)
data/       banco, relatórios e anexos locais (ignorados pelo Git)
```

## Privacidade

- Nenhuma telemetria. O sistema só fala com os serviços que você configurar: Pluggy, o seu serviço
  de WhatsApp para relatórios, a cotação pública do Banco Central e, se quiser, Google Agenda e
  uma IA paga com a sua chave.
- Exemplos e prints deste repositório usam apenas dados fictícios.
