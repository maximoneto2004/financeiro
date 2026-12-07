import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ProgressBar } from "../../components/Progress";
import { Badge, Button, Card, Empty } from "../../components/ui";
import { formatBRL, formatShortMonth } from "../../lib/format";
import { centsToInput, parseMoney } from "../../lib/money";
import { CategoryDot, CategorySelect } from "./CategorySelect";
import { api, type BudgetLine, type Owner } from "./api";
import { useCategories } from "./categoryIndex";

const input = "rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm";

export function BudgetsPage({ owner }: { owner: Owner }) {
  const queryClient = useQueryClient();
  const categories = useCategories();
  const budgets = useQuery({ queryKey: ["budgets", owner], queryFn: () => api.budgets(owner) });
  const [categoryId, setCategoryId] = useState<number>();
  const [amount, setAmount] = useState("");

  const save = useMutation({
    mutationFn: ({ id, cents }: { id: number; cents: number }) => api.setBudget(id, cents),
    onSuccess: () => {
      setAmount("");
      setCategoryId(undefined);
      void queryClient.invalidateQueries({ queryKey: ["budgets"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const delivery = categories.list.find(
    (c) => c.name === "Delivery" && categories.byId.get(c.parent_id ?? -1)?.name === "Alimentação",
  );
  const hasDelivery = budgets.data?.some((b) => b.category_id === delivery?.id);
  const cents = parseMoney(amount);

  return (
    <div className="space-y-6">
      <Card title="Definir limite mensal">
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (categoryId && cents !== null) save.mutate({ id: categoryId, cents });
          }}
        >
          <label className="flex flex-col gap-1 text-xs text-slate-500">
            Categoria
            <CategorySelect
              value={categoryId}
              onChange={setCategoryId}
              index={categories}
              placeholder="Escolha…"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs text-slate-500">
            Limite por mês
            <input
              className={`${input} w-36`}
              placeholder="ex.: 400,00"
              inputMode="decimal"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
            />
          </label>
          <Button type="submit" disabled={!categoryId || cents === null || save.isPending}>
            Salvar
          </Button>
          {delivery && !hasDelivery && (
            <Button
              variant="ghost"
              onClick={() => {
                setCategoryId(delivery.id);
                setAmount("400,00");
              }}
            >
              Sugestão: limite para o iFood
            </Button>
          )}
        </form>
        <p className="mt-3 text-xs text-slate-500">
          O limite vale deste mês em diante, até você mudar. O limite de uma categoria geral (ex.:
          Alimentação) soma as subcategorias. Use 0 para remover.
        </p>
      </Card>

      <Card title="Este mês">
        {budgets.data?.length ? (
          <ul className="space-y-4">
            {budgets.data.map((line) => (
              <BudgetRow
                key={line.category_id}
                line={line}
                onEdit={() => {
                  setCategoryId(line.category_id);
                  setAmount(centsToInput(line.limit_cents));
                  window.scrollTo({ top: 0, behavior: "smooth" });
                }}
              />
            ))}
          </ul>
        ) : (
          <Empty>Nenhum limite definido ainda.</Empty>
        )}
      </Card>
    </div>
  );
}

function BudgetRow({ line, onEdit }: { line: BudgetLine; onEdit: () => void }) {
  const tone = line.status === "over" ? "rose" : line.status === "warning" ? "amber" : "teal";
  const left = line.limit_cents - line.spent_cents;
  return (
    <li>
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className="flex items-center gap-2 font-medium">
          <CategoryDot color={line.color} />
          {line.parent_name ? `${line.parent_name} › ` : ""}
          {line.category_name}
          {line.status === "over" && <Badge tone="red">⚠️ estourou</Badge>}
          {line.status === "warning" && <Badge tone="amber">perto do limite</Badge>}
        </span>
        <span className="tabular-nums">
          {formatBRL(line.spent_cents)} de {formatBRL(line.limit_cents)}
          <button type="button" onClick={onEdit} className="ml-3 text-xs text-teal-700 underline">
            editar
          </button>
        </span>
      </div>
      <ProgressBar share={line.share} tone={tone} className="mt-1.5" />
      <p className="mt-1 text-xs text-slate-500">
        {left >= 0 ? `Restam ${formatBRL(left)}` : `${formatBRL(-left)} acima do limite`} ·{" "}
        {line.share}%
        {line.inherited_from && ` · limite definido em ${formatShortMonth(line.inherited_from)}`}
      </p>
    </li>
  );
}
