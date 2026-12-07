import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Button, Card, Empty } from "../../components/ui";
import { CategorySelect } from "./CategorySelect";
import { api, type Rule, type RuleInput } from "./api";
import { useCategories } from "./categoryIndex";

const input = "rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm";
const empty: RuleInput = {
  pattern: "",
  is_regex: false,
  field: "description",
  category_id: 0,
  priority: 100,
  active: true,
};

export function RulesPage() {
  const queryClient = useQueryClient();
  const categories = useCategories();
  const rules = useQuery({ queryKey: ["rules"], queryFn: api.rules });
  const [form, setForm] = useState<RuleInput>(empty);
  const [editing, setEditing] = useState<number | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["rules"] });
    void queryClient.invalidateQueries({ queryKey: ["transactions"] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  };
  const save = useMutation({
    mutationFn: async (body: RuleInput) => {
      if (editing) {
        await api.updateRule(editing, body);
        return "Regra atualizada. Use “Recategorizar tudo” para aplicar no histórico.";
      }
      const result = await api.createRule(body);
      return `Regra criada e aplicada a ${result.applied} transações.`;
    },
    onSuccess: (text) => {
      setMessage(text);
      setForm(empty);
      setEditing(null);
      invalidate();
    },
  });
  const preview = useMutation({ mutationFn: api.previewRule });
  const remove = useMutation({ mutationFn: api.deleteRule, onSuccess: invalidate });
  const toggle = useMutation({
    mutationFn: (rule: Rule) => api.updateRule(rule.id, { ...rule, active: !rule.active }),
    onSuccess: invalidate,
  });
  const recategorize = useMutation({
    mutationFn: api.recategorize,
    onSuccess: (result) => {
      setMessage(`${result.changed} transações recategorizadas.`);
      invalidate();
    },
  });

  const valid = form.pattern.trim() && form.category_id;

  return (
    <div className="space-y-6">
      <Card title={editing ? "Editar regra" : "Nova regra"}>
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (valid) save.mutate(form);
          }}
        >
          <label className="flex grow flex-col gap-1 text-xs text-slate-500">
            Quando a descrição contiver
            <input
              className={input}
              value={form.pattern}
              placeholder="ex.: UBER ou \bnetflix\b"
              onChange={(e) => setForm({ ...form, pattern: e.target.value })}
            />
          </label>
          <label className="flex items-center gap-2 pb-2 text-sm text-slate-600">
            <input
              type="checkbox"
              checked={form.is_regex}
              onChange={(e) => setForm({ ...form, is_regex: e.target.checked })}
            />
            expressão regular
          </label>
          <label className="flex flex-col gap-1 text-xs text-slate-500">
            Categoria
            <CategorySelect
              value={form.category_id || undefined}
              onChange={(id) => setForm({ ...form, category_id: id ?? 0 })}
              index={categories}
              placeholder="Escolha…"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs text-slate-500">
            Prioridade
            <input
              type="number"
              className={`${input} w-20`}
              value={form.priority}
              onChange={(e) => setForm({ ...form, priority: Number(e.target.value) })}
            />
          </label>
          <Button variant="ghost" disabled={!valid} onClick={() => valid && preview.mutate(form)}>
            Testar
          </Button>
          <Button type="submit" disabled={!valid || save.isPending}>
            {editing ? "Salvar" : "Criar e aplicar"}
          </Button>
          {editing && (
            <Button
              variant="ghost"
              onClick={() => {
                setEditing(null);
                setForm(empty);
              }}
            >
              Cancelar
            </Button>
          )}
        </form>
        {preview.data && (
          <p className="mt-2 text-sm text-slate-600">
            Essa regra pega {preview.data.matches} transações do histórico.
          </p>
        )}
        {(save.error || preview.error) && (
          <p className="mt-2 text-sm text-rose-700">{(save.error ?? preview.error)?.message}</p>
        )}
        <p className="mt-3 text-xs text-slate-500">
          A ordem de categorização é: suas regras (menor prioridade primeiro) → categoria do banco →
          “A categorizar”. Categorias que você mudou à mão nunca são alteradas pelas regras.
        </p>
      </Card>

      {message && (
        <p className="rounded-lg bg-emerald-50 px-4 py-2 text-sm text-emerald-900">{message}</p>
      )}

      <Card
        title="Suas regras"
        action={
          <Button
            variant="ghost"
            onClick={() => recategorize.mutate()}
            disabled={recategorize.isPending}
          >
            Recategorizar tudo
          </Button>
        }
      >
        {rules.data?.length ? (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-500">
                <th className="py-2 font-medium">Prioridade</th>
                <th className="py-2 font-medium">Padrão</th>
                <th className="py-2 font-medium">Categoria</th>
                <th className="py-2" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rules.data.map((rule) => (
                <tr key={rule.id} className={rule.active ? undefined : "opacity-50"}>
                  <td className="py-2 tabular-nums">{rule.priority}</td>
                  <td className="py-2 font-mono text-xs">
                    {rule.pattern} {rule.is_regex && <Badge>regex</Badge>}
                  </td>
                  <td className="py-2">{categories.label(rule.category_id)}</td>
                  <td className="py-2 text-right text-xs whitespace-nowrap">
                    <button
                      type="button"
                      className="mr-3 text-teal-700"
                      onClick={() => {
                        setEditing(rule.id);
                        setForm({ ...rule });
                      }}
                    >
                      editar
                    </button>
                    <button
                      type="button"
                      className="mr-3 text-slate-500"
                      onClick={() => toggle.mutate(rule)}
                    >
                      {rule.active ? "desativar" : "ativar"}
                    </button>
                    <button
                      type="button"
                      className="text-slate-400 hover:text-rose-600"
                      onClick={() => remove.mutate(rule.id)}
                    >
                      remover
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <Empty>Nenhuma regra ainda.</Empty>
        )}
      </Card>
    </div>
  );
}
