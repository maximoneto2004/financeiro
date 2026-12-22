import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Badge, Button, Card, Empty } from "../../components/ui";
import { lastDays, monthRange } from "../../lib/dates";
import { formatBRL, formatDate, formatMoney } from "../../lib/format";
import { AiSuggestions } from "./AiSuggestions";
import { CategoryDot, CategorySelect } from "./CategorySelect";
import {
  api,
  type Owner,
  type RuleSuggestion,
  type Transaction,
  type TransactionFilters,
} from "./api";
import { useCategories } from "./categoryIndex";

const PAGE_SIZE = 50;

type Period = "month" | "last-month" | "90d" | "year" | "all" | "custom";

const periods: { value: Period; label: string }[] = [
  { value: "month", label: "Este mês" },
  { value: "last-month", label: "Mês passado" },
  { value: "90d", label: "Últimos 90 dias" },
  { value: "year", label: "Este ano" },
  { value: "all", label: "Tudo" },
  { value: "custom", label: "Personalizado" },
];

function periodRange(period: Period, custom: { from: string; to: string }) {
  const today = new Date();
  switch (period) {
    case "month":
      return monthRange(0, today);
    case "last-month":
      return monthRange(-1, today);
    case "90d":
      return lastDays(90, today);
    case "year":
      return { from: `${today.getFullYear()}-01-01`, to: `${today.getFullYear()}-12-31` };
    case "custom":
      return custom;
    default:
      return { from: "", to: "" };
  }
}

function useDebounced<T>(value: T, ms = 300): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return debounced;
}

const select = "rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm";

export function TransactionsPage({ owner }: { owner: Owner }) {
  const queryClient = useQueryClient();
  const categories = useCategories();
  const accounts = useQuery({ queryKey: ["accounts", "all"], queryFn: () => api.accounts("all") });
  const accountName = new Map((accounts.data ?? []).map((a) => [a.id, a.name]));

  const [period, setPeriod] = useState<Period>("month");
  const [custom, setCustom] = useState(monthRange(0));
  const [accountId, setAccountId] = useState<number>();
  const [categoryId, setCategoryId] = useState<number>();
  const [uncategorized, setUncategorized] = useState(false);
  const [internal, setInternal] = useState<TransactionFilters["internal"]>("include");
  const [direction, setDirection] = useState<TransactionFilters["direction"]>();
  const [searchInput, setSearchInput] = useState("");
  const search = useDebounced(searchInput);
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [bulkCategory, setBulkCategory] = useState<number>();
  const [suggestion, setSuggestion] = useState<RuleSuggestion | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const range = periodRange(period, custom);
  const filters: TransactionFilters = {
    owner,
    date_from: range.from || undefined,
    date_to: range.to || undefined,
    account_id: accountId,
    category_id: categoryId,
    uncategorized: uncategorized || undefined,
    search: search || undefined,
    internal,
    direction,
    limit: PAGE_SIZE,
    offset: page * PAGE_SIZE,
  };
  const filterKey = JSON.stringify({ ...filters, offset: undefined });
  const [lastFilterKey, setLastFilterKey] = useState(filterKey);
  if (filterKey !== lastFilterKey) {
    // Filters changed: back to the first page with nothing selected.
    setLastFilterKey(filterKey);
    setPage(0);
    setSelected(new Set());
  }

  const txs = useQuery({
    queryKey: ["transactions", filters],
    queryFn: () => api.transactions(filters),
    placeholderData: keepPreviousData,
  });
  const review = useQuery({ queryKey: ["transfers-review"], queryFn: api.transfersToReview });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["transactions"] });
    void queryClient.invalidateQueries({ queryKey: ["transfers-review"] });
    void queryClient.invalidateQueries({ queryKey: ["summary"] });
  };

  const update = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Parameters<typeof api.updateTransaction>[1] }) =>
      api.updateTransaction(id, body),
    onSuccess: (result) => {
      if (result.rule_suggestion) setSuggestion(result.rule_suggestion);
      refresh();
    },
  });
  const createRule = useMutation({
    mutationFn: api.createRule,
    onSuccess: (result) => {
      setSuggestion(null);
      setMessage(`Regra criada. ${result.applied} transações recategorizadas.`);
      refresh();
    },
  });
  const bulk = useMutation({
    mutationFn: ({ ids, category }: { ids: number[]; category: number }) =>
      api.bulkCategory(ids, category),
    onSuccess: (result) => {
      setSelected(new Set());
      setMessage(`${result.updated} transações atualizadas.`);
      refresh();
    },
  });
  const [showAllPairs, setShowAllPairs] = useState(false);
  const confirmAll = useMutation({
    mutationFn: api.confirmAllTransfers,
    onSuccess: (result) => {
      setMessage(`${result.confirmed} transferências confirmadas.`);
      refresh();
    },
  });
  const detect = useMutation({
    mutationFn: api.detectTransfers,
    onSuccess: (result) => {
      setMessage(`${result.pairs} novos pares de transferência encontrados.`);
      refresh();
    },
  });

  const items = txs.data?.items ?? [];
  const total = txs.data?.total ?? 0;
  const allSelected = items.length > 0 && items.every((t) => selected.has(t.id));

  const toggle = (id: number) => {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelected(next);
  };

  return (
    <div className="space-y-4">
      {!!review.data?.length && (
        <Card
          title={`Transferências entre suas contas para conferir (${review.data.length})`}
          action={
            <div className="flex gap-2">
              {review.data.length > 3 && (
                <Button variant="ghost" onClick={() => setShowAllPairs(!showAllPairs)}>
                  {showAllPairs ? "Mostrar menos" : "Ver todas"}
                </Button>
              )}
              <Button onClick={() => confirmAll.mutate()} disabled={confirmAll.isPending}>
                Confirmar todas
              </Button>
            </div>
          }
        >
          <p className="mb-3 text-xs text-slate-500">
            Movimentos entre contas suas (pares com o mesmo valor ou marcados pelo banco). Eles
            ficam fora dos gastos. Confirme ou desfaça.
          </p>
          <ul className="divide-y divide-slate-100 text-sm">
            {review.data.slice(0, showAllPairs ? undefined : 3).map(({ outflow, inflow }) => {
              const main = (outflow ?? inflow)!;
              const amount = formatBRL(Math.abs(main.amount_cents));
              return (
                <li
                  key={main.id}
                  className="flex flex-wrap items-center justify-between gap-3 py-2"
                >
                  <div>
                    {outflow && inflow ? (
                      <>
                        <p className="font-medium">
                          {amount}: {accountName.get(outflow.account_id)} →{" "}
                          {accountName.get(inflow.account_id)}
                        </p>
                        <p className="text-xs text-slate-500">
                          {formatDate(outflow.date)} “{outflow.description}” ·{" "}
                          {formatDate(inflow.date)} “{inflow.description}”
                        </p>
                      </>
                    ) : (
                      <>
                        <p className="font-medium">
                          {amount} {main.amount_cents < 0 ? "saindo de" : "entrando em"}{" "}
                          {accountName.get(main.account_id)}
                        </p>
                        <p className="text-xs text-slate-500">
                          {formatDate(main.date)} “{main.description}” · o banco marcou como
                          transferência entre contas suas (a outra conta não está sincronizada)
                        </p>
                      </>
                    )}
                  </div>
                  <div className="flex gap-2">
                    <Button
                      onClick={() =>
                        update.mutate({ id: main.id, body: { is_internal_transfer: true } })
                      }
                    >
                      Confirmar
                    </Button>
                    <Button
                      variant="ghost"
                      onClick={() =>
                        update.mutate({ id: main.id, body: { is_internal_transfer: false } })
                      }
                    >
                      Não é transferência
                    </Button>
                  </div>
                </li>
              );
            })}
          </ul>
        </Card>
      )}

      <Card>
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-xs text-slate-500">
            Período
            <select
              className={select}
              value={period}
              onChange={(e) => setPeriod(e.target.value as Period)}
            >
              {periods.map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label}
                </option>
              ))}
            </select>
          </label>
          {period === "custom" && (
            <>
              <label className="flex flex-col gap-1 text-xs text-slate-500">
                De
                <input
                  type="date"
                  className={select}
                  value={custom.from}
                  onChange={(e) => setCustom({ ...custom, from: e.target.value })}
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-slate-500">
                Até
                <input
                  type="date"
                  className={select}
                  value={custom.to}
                  onChange={(e) => setCustom({ ...custom, to: e.target.value })}
                />
              </label>
            </>
          )}
          <label className="flex flex-col gap-1 text-xs text-slate-500">
            Conta
            <select
              className={select}
              value={accountId ?? ""}
              onChange={(e) => setAccountId(e.target.value ? Number(e.target.value) : undefined)}
            >
              <option value="">Todas</option>
              {accounts.data?.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} ({a.owner_type})
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-xs text-slate-500">
            Categoria
            <CategorySelect
              value={categoryId}
              onChange={setCategoryId}
              index={categories}
              placeholder="Todas"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs text-slate-500">
            Tipo
            <select
              className={select}
              value={direction ?? ""}
              onChange={(e) =>
                setDirection((e.target.value || undefined) as TransactionFilters["direction"])
              }
            >
              <option value="">Entradas e saídas</option>
              <option value="out">Só saídas</option>
              <option value="in">Só entradas</option>
            </select>
          </label>
          <label className="flex flex-col gap-1 text-xs text-slate-500">
            Transferências internas
            <select
              className={select}
              value={internal}
              onChange={(e) => setInternal(e.target.value as TransactionFilters["internal"])}
            >
              <option value="include">Mostrar</option>
              <option value="exclude">Esconder</option>
              <option value="only">Só elas</option>
              <option value="review">A conferir</option>
            </select>
          </label>
          <label className="flex grow flex-col gap-1 text-xs text-slate-500">
            Busca
            <input
              className={select}
              placeholder="Descrição ou nota"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
            />
          </label>
          <label className="flex items-center gap-2 pb-2 text-sm text-slate-600">
            <input
              type="checkbox"
              checked={uncategorized}
              onChange={(e) => setUncategorized(e.target.checked)}
            />
            Só “A categorizar”
          </label>
        </div>
      </Card>

      {uncategorized && <AiSuggestions />}

      {suggestion && (
        <RuleSuggestionBar
          suggestion={suggestion}
          categoryLabel={categories.label(suggestion.category_id)}
          busy={createRule.isPending}
          onCreate={(pattern) =>
            createRule.mutate({ pattern, category_id: suggestion.category_id })
          }
          onDismiss={() => setSuggestion(null)}
        />
      )}
      {message && (
        <p className="flex items-center justify-between rounded-lg bg-emerald-50 px-4 py-2 text-sm text-emerald-900">
          {message}
          <button type="button" className="text-xs underline" onClick={() => setMessage(null)}>
            fechar
          </button>
        </p>
      )}

      <Card
        title={
          <span>
            {total} transações
            <span className="ml-3 text-sm font-normal text-slate-500">
              entradas{" "}
              <span className="text-emerald-700">{formatBRL(txs.data?.income_cents ?? 0)}</span> ·
              gastos{" "}
              <span className="text-rose-700">{formatBRL(txs.data?.expense_cents ?? 0)}</span>
            </span>
          </span>
        }
        action={
          <Button variant="ghost" onClick={() => detect.mutate()} disabled={detect.isPending}>
            Procurar transferências
          </Button>
        }
      >
        {selected.size > 0 && (
          <div className="mb-3 flex flex-wrap items-center gap-3 rounded-lg bg-slate-50 px-3 py-2 text-sm">
            <span>{selected.size} selecionadas → mudar categoria para</span>
            <CategorySelect
              value={bulkCategory}
              onChange={setBulkCategory}
              index={categories}
              placeholder="Escolha…"
            />
            <Button
              disabled={!bulkCategory || bulk.isPending}
              onClick={() =>
                bulkCategory && bulk.mutate({ ids: [...selected], category: bulkCategory })
              }
            >
              Aplicar
            </Button>
          </div>
        )}
        {items.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-slate-500">
                  <th className="w-8 py-2">
                    <input
                      type="checkbox"
                      checked={allSelected}
                      onChange={() =>
                        setSelected(allSelected ? new Set() : new Set(items.map((t) => t.id)))
                      }
                    />
                  </th>
                  <th className="py-2 font-medium">Data</th>
                  <th className="py-2 font-medium">Descrição</th>
                  <th className="py-2 font-medium">Categoria</th>
                  <th className="py-2 text-right font-medium">Valor</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((tx) => (
                  <TransactionRow
                    key={tx.id}
                    tx={tx}
                    accountName={accountName.get(tx.account_id) ?? ""}
                    selected={selected.has(tx.id)}
                    onToggle={() => toggle(tx.id)}
                    onUpdate={(body) => update.mutate({ id: tx.id, body })}
                    categories={categories}
                  />
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty>{txs.isPending ? "Carregando…" : "Nenhuma transação com esses filtros."}</Empty>
        )}
        {total > PAGE_SIZE && (
          <div className="mt-4 flex items-center justify-end gap-3 text-sm">
            <Button variant="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>
              Anterior
            </Button>
            <span className="text-slate-500">
              {page + 1} de {Math.ceil(total / PAGE_SIZE)}
            </span>
            <Button
              variant="ghost"
              disabled={(page + 1) * PAGE_SIZE >= total}
              onClick={() => setPage(page + 1)}
            >
              Próxima
            </Button>
          </div>
        )}
      </Card>
    </div>
  );
}

function RuleSuggestionBar({
  suggestion,
  categoryLabel,
  busy,
  onCreate,
  onDismiss,
}: {
  suggestion: RuleSuggestion;
  categoryLabel: string;
  busy: boolean;
  onCreate: (pattern: string) => void;
  onDismiss: () => void;
}) {
  const [pattern, setPattern] = useState(suggestion.pattern);
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-950">
      <span>Criar regra: quando a descrição tiver</span>
      <input
        value={pattern}
        onChange={(e) => setPattern(e.target.value)}
        className="rounded-md border border-sky-200 bg-white px-2 py-1"
      />
      <span>
        → <strong>{categoryLabel}</strong>
        {suggestion.matches > 0 && ` (muda mais ${suggestion.matches} transações)`}
      </span>
      <div className="ml-auto flex gap-2">
        <Button disabled={busy || !pattern.trim()} onClick={() => onCreate(pattern.trim())}>
          Criar regra
        </Button>
        <Button variant="ghost" onClick={onDismiss}>
          Agora não
        </Button>
      </div>
    </div>
  );
}

function TransactionRow({
  tx,
  accountName,
  selected,
  onToggle,
  onUpdate,
  categories,
}: {
  tx: Transaction;
  accountName: string;
  selected: boolean;
  onToggle: () => void;
  onUpdate: (body: Parameters<typeof api.updateTransaction>[1]) => void;
  categories: ReturnType<typeof useCategories>;
}) {
  const [editingNote, setEditingNote] = useState(false);
  const [note, setNote] = useState(tx.notes ?? "");
  const category = tx.category_id ? categories.byId.get(tx.category_id) : undefined;

  const saveNote = () => {
    setEditingNote(false);
    if ((tx.notes ?? "") !== note) onUpdate({ notes: note });
  };

  return (
    <tr className={selected ? "bg-teal-50/50" : undefined}>
      <td className="py-2 align-top">
        <input type="checkbox" checked={selected} onChange={onToggle} />
      </td>
      <td className="py-2 pr-3 align-top whitespace-nowrap text-slate-500 tabular-nums">
        {formatDate(tx.date)}
      </td>
      <td className="py-2 pr-3 align-top">
        <div className="flex flex-wrap items-center gap-1.5">
          <span>{tx.description}</span>
          {tx.installment_number && tx.installment_total && tx.installment_total > 1 && (
            <Badge>
              parcela {tx.installment_number}/{tx.installment_total}
            </Badge>
          )}
          {tx.status === "pending" && <Badge tone="amber">pendente</Badge>}
          {tx.is_internal_transfer && (
            <Badge tone={tx.internal_status === "confirmed" ? "slate" : "blue"}>
              transferência interna{tx.internal_status === "auto" ? " (a conferir)" : ""}
            </Badge>
          )}
        </div>
        <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-slate-400">
          <span>{accountName}</span>
          {editingNote ? (
            <input
              autoFocus
              value={note}
              onChange={(e) => setNote(e.target.value)}
              onBlur={saveNote}
              onKeyDown={(e) => e.key === "Enter" && saveNote()}
              className="rounded border border-slate-200 px-1.5 py-0.5 text-xs text-slate-700"
              placeholder="Escreva uma nota"
            />
          ) : (
            <button
              type="button"
              onClick={() => setEditingNote(true)}
              className="text-slate-500 hover:text-teal-700"
            >
              {tx.notes ? `📝 ${tx.notes}` : "+ nota"}
            </button>
          )}
          <button
            type="button"
            className="text-slate-500 hover:text-teal-700"
            onClick={() => onUpdate({ is_internal_transfer: !tx.is_internal_transfer })}
          >
            {tx.is_internal_transfer ? "não é transferência" : "marcar como transferência"}
          </button>
        </div>
      </td>
      <td className="py-2 pr-3 align-top">
        <div className="flex items-center gap-2">
          <CategoryDot color={category?.color} />
          <CategorySelect
            value={tx.category_id}
            onChange={(id) => id && onUpdate({ category_id: id })}
            index={categories}
            className="max-w-52"
          />
        </div>
        {tx.category_source === "rule" && (
          <p className="mt-0.5 text-xs text-slate-400">por regra</p>
        )}
      </td>
      <td
        className={`py-2 text-right align-top whitespace-nowrap tabular-nums ${
          tx.amount_cents < 0 ? "text-rose-700" : "text-emerald-700"
        }`}
      >
        {formatBRL(tx.amount_cents)}
        {tx.currency !== "BRL" && tx.original_amount_cents !== null && (
          <p className="text-xs text-slate-400" title="Valor original, convertido para reais">
            {formatMoney(tx.original_amount_cents, tx.currency)}
          </p>
        )}
      </td>
    </tr>
  );
}
