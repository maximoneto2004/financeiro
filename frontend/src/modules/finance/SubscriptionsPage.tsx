import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Button, Card, Empty, StatCard } from "../../components/ui";
import { formatBRL, formatDate } from "../../lib/format";
import { api, type Owner, type RecurringCharge } from "./api";

export function SubscriptionsPage({ owner }: { owner: Owner }) {
  const queryClient = useQueryClient();
  const recurring = useQuery({
    queryKey: ["recurring", owner],
    queryFn: () => api.recurring(owner),
  });
  const update = useMutation({
    mutationFn: ({ key, body }: { key: string; body: { name?: string; ignored?: boolean } }) =>
      api.updateRecurring(key, body),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["recurring"] }),
  });
  const [showInactive, setShowInactive] = useState(false);

  const data = recurring.data;
  if (!data)
    return (
      <Empty>{recurring.isError ? "Não consegui carregar as assinaturas." : "Carregando…"}</Empty>
    );

  const active = data.charges.filter((c) => c.active && !c.ignored);
  const ai = active.filter((c) => c.is_ai);
  const others = data.charges.filter((c) => !c.active || c.ignored);

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Assinaturas por mês"
          value={formatBRL(data.monthly_cents)}
          hint={`${active.length} cobranças ativas`}
        />
        <StatCard label="Por ano" value={formatBRL(data.annual_cents)} />
        <StatCard
          label="IA por mês"
          value={formatBRL(data.ai_monthly_cents)}
          tone="text-violet-700"
          hint={`${ai.length} ferramentas de IA`}
        />
        <StatCard
          label="IA por ano"
          value={formatBRL(data.ai_annual_cents)}
          tone="text-violet-700"
        />
      </div>

      {ai.length > 0 && (
        <Card title="Ferramentas de IA">
          <ChargeList charges={ai} onUpdate={(key, body) => update.mutate({ key, body })} />
        </Card>
      )}

      <Card title="Cobranças recorrentes">
        <p className="mb-3 text-xs text-slate-500">
          Detectadas pelo histórico: mesmo estabelecimento, valor parecido e intervalo regular
          (semanal, mensal ou anual). Ignore o que não for assinatura; renomeie para facilitar.
        </p>
        {active.length === 0 ? (
          <Empty>Nenhuma cobrança recorrente encontrada ainda.</Empty>
        ) : (
          <ChargeList
            charges={active.filter((c) => !c.is_ai)}
            onUpdate={(key, body) => update.mutate({ key, body })}
          />
        )}
      </Card>

      {others.length > 0 && (
        <Card
          title={`Canceladas ou ignoradas (${others.length})`}
          action={
            <Button variant="ghost" onClick={() => setShowInactive(!showInactive)}>
              {showInactive ? "Esconder" : "Mostrar"}
            </Button>
          }
        >
          {showInactive && (
            <ChargeList charges={others} onUpdate={(key, body) => update.mutate({ key, body })} />
          )}
        </Card>
      )}
    </div>
  );
}

function ChargeList({
  charges,
  onUpdate,
}: {
  charges: RecurringCharge[];
  onUpdate: (key: string, body: { name?: string; ignored?: boolean }) => void;
}) {
  const [editing, setEditing] = useState<string | null>(null);
  const [name, setName] = useState("");
  return (
    <ul className="divide-y divide-slate-100 text-sm">
      {charges.map((c) => (
        <li key={c.key} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
          <div className="min-w-0">
            {editing === c.key ? (
              <form
                className="flex gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  onUpdate(c.key, { name });
                  setEditing(null);
                }}
              >
                <input
                  autoFocus
                  className="rounded-lg border border-slate-200 px-2 py-1 text-sm"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
                <Button type="submit">Salvar</Button>
              </form>
            ) : (
              <p className="flex items-center gap-2 font-medium">
                {c.name}
                {c.is_ai && <Badge tone="blue">IA</Badge>}
                {!c.active && <Badge>parou</Badge>}
                {c.ignored && <Badge>ignorada</Badge>}
              </p>
            )}
            <p className="text-xs text-slate-500">
              {c.cadence_label} · {c.occurrences} cobranças · última {formatDate(c.last_date)}
              {c.active && ` · próxima ~${formatDate(c.next_date)}`}
              {c.category && ` · ${c.category.replace("/", " › ")}`}
            </p>
          </div>
          <div className="flex items-center gap-3">
            <div className="text-right tabular-nums">
              <p className="font-medium">{formatBRL(c.average_cents)}</p>
              {c.cadence !== "monthly" && (
                <p className="text-xs text-slate-500">≈ {formatBRL(c.monthly_cents)}/mês</p>
              )}
            </div>
            <div className="flex gap-2 text-xs">
              <button
                type="button"
                className="text-teal-700"
                onClick={() => {
                  setEditing(c.key);
                  setName(c.name);
                }}
              >
                renomear
              </button>
              <button
                type="button"
                className="text-slate-400 hover:text-rose-600"
                onClick={() => onUpdate(c.key, { ignored: !c.ignored })}
              >
                {c.ignored ? "voltar a contar" : "ignorar"}
              </button>
            </div>
          </div>
        </li>
      ))}
    </ul>
  );
}
