import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Card } from "../../components/ui";
import { formatMoney } from "../../lib/format";
import { api, type RecurringIncomeInput } from "./api";

const empty: RecurringIncomeInput = {
  name: "",
  currency: "USD",
  amount_cents: 0,
  day_of_month: 5,
  owner_type: "PJ",
  match_text: null,
  active: true,
};

const input = "rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm";

export function RecurringIncomeEditor({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient();
  const incomes = useQuery({ queryKey: ["recurring-incomes"], queryFn: api.recurringIncomes });
  const [form, setForm] = useState<RecurringIncomeInput>(empty);
  const [amount, setAmount] = useState("");
  const [editingId, setEditingId] = useState<number | null>(null);

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["recurring-incomes"] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  };
  const save = useMutation({
    mutationFn: (body: RecurringIncomeInput) =>
      editingId ? api.updateRecurringIncome(editingId, body) : api.createRecurringIncome(body),
    onSuccess: () => {
      setForm(empty);
      setAmount("");
      setEditingId(null);
      invalidate();
    },
  });
  const remove = useMutation({ mutationFn: api.deleteRecurringIncome, onSuccess: invalidate });

  const cents = Math.round(Number(amount.replace(/\./g, "").replace(",", ".")) * 100);

  return (
    <Card
      title="Renda recorrente"
      action={
        <Button variant="ghost" onClick={onClose}>
          Fechar
        </Button>
      }
    >
      <ul className="mb-4 divide-y divide-slate-100 text-sm">
        {incomes.data?.map((inc) => (
          <li key={inc.id} className="flex items-center justify-between py-2">
            <span>
              {inc.name}: {formatMoney(inc.amount_cents, inc.currency)} todo dia {inc.day_of_month}{" "}
              ({inc.owner_type})
            </span>
            <span className="flex gap-2">
              <Button
                variant="ghost"
                onClick={() => {
                  setEditingId(inc.id);
                  setForm({ ...inc });
                  setAmount((inc.amount_cents / 100).toFixed(2).replace(".", ","));
                }}
              >
                Editar
              </Button>
              <Button variant="ghost" onClick={() => remove.mutate(inc.id)}>
                Remover
              </Button>
            </span>
          </li>
        ))}
      </ul>
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (form.name && cents > 0) save.mutate({ ...form, amount_cents: cents });
        }}
      >
        <label className="flex flex-col gap-1 text-xs text-slate-500">
          Nome
          <input
            className={input}
            value={form.name}
            placeholder="Salário"
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-slate-500">
          Moeda
          <select
            className={input}
            value={form.currency}
            onChange={(e) => setForm({ ...form, currency: e.target.value as "BRL" | "USD" })}
          >
            <option value="USD">Dólar (US$)</option>
            <option value="BRL">Real (R$)</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs text-slate-500">
          Valor
          <input
            className={`${input} w-32`}
            inputMode="decimal"
            placeholder="4.000,00"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-slate-500">
          Dia previsto
          <input
            className={`${input} w-20`}
            type="number"
            min={1}
            max={31}
            value={form.day_of_month}
            onChange={(e) => setForm({ ...form, day_of_month: Number(e.target.value) })}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-slate-500">
          Conta
          <select
            className={input}
            value={form.owner_type}
            onChange={(e) => setForm({ ...form, owner_type: e.target.value as "PF" | "PJ" })}
          >
            <option value="PJ">PJ</option>
            <option value="PF">PF</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs text-slate-500">
          Texto na descrição (opcional)
          <input
            className={input}
            placeholder="ex.: nome da empresa"
            value={form.match_text ?? ""}
            onChange={(e) => setForm({ ...form, match_text: e.target.value || null })}
          />
        </label>
        <Button type="submit" disabled={!form.name || !(cents > 0) || save.isPending}>
          {editingId ? "Salvar" : "Adicionar"}
        </Button>
      </form>
      {save.error && <p className="mt-2 text-sm text-rose-700">{save.error.message}</p>}
    </Card>
  );
}
