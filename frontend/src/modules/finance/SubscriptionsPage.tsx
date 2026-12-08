import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Donut } from "../../components/charts";
import { Collapsible, Badge, Button, Empty, StatCard } from "../../components/ui";
import { OTHERS, PALETTE, foldSlices } from "../../lib/chartTheme";
import { formatBRL, formatDate, formatShortMonth } from "../../lib/format";
import { api, type AiTool, type Owner, type RecurringCharge } from "./api";

// Known groups keep their color; anything else follows, in alphabetical order.
const GROUP_ORDER = ["IA", "Streaming", "Software"];

/** "Assinaturas › Streaming" -> "Streaming"; "Moradia › Aluguel" -> "Moradia". */
function groupOf(category: string | null): string {
  if (!category) return "Sem categoria";
  const parts = category.split(/\s*(?:›|>|\/)\s*/);
  return parts[0] === "Assinaturas" && parts[1] ? parts[1] : parts[0];
}

function SplitCard({ charges, tools }: { charges: RecurringCharge[]; tools: AiTool[] }) {
  const totals = new Map<string, number>();
  const add = (group: string, cents: number) => totals.set(group, (totals.get(group) ?? 0) + cents);
  tools.forEach((t) => add("IA", t.monthly_cents));
  charges.forEach((c) => add(groupOf(c.category), c.monthly_cents));
  const extra = [...totals.keys()].filter((g) => !GROUP_ORDER.includes(g)).sort();
  const order = [...GROUP_ORDER, ...extra];
  const slices = foldSlices(
    [...totals.entries()].map(([group, cents]) => ({
      key: group,
      label: group,
      color: PALETTE[order.indexOf(group)] ?? OTHERS,
      cents,
    })),
  );
  return (
    <Collapsible id="finance:subscriptions-split" title="Para onde vão as assinaturas">
      <Donut slices={slices} centerLabel="por mês" emptyText="Nenhuma assinatura ativa." />
    </Collapsible>
  );
}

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

  const data = recurring.data;
  if (!data)
    return (
      <Empty>{recurring.isError ? "Não consegui carregar as assinaturas." : "Carregando…"}</Empty>
    );

  const active = data.charges.filter((c) => c.active && !c.ignored && !c.is_ai);
  const others = data.charges.filter((c) => (!c.active || c.ignored) && !c.is_ai);

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Assinaturas por mês"
          value={formatBRL(data.monthly_cents)}
          hint={`${active.length + data.ai_tools.length} cobranças ativas`}
        />
        <StatCard label="Por ano" value={formatBRL(data.annual_cents)} />
        <StatCard
          label="IA por mês"
          value={formatBRL(data.ai_monthly_cents)}
          tone="text-violet-700"
          hint={`${data.ai_tools.length} ferramentas de IA`}
        />
        <StatCard
          label="IA por ano"
          value={formatBRL(data.ai_annual_cents)}
          tone="text-violet-700"
        />
      </div>

      <SplitCard charges={active} tools={data.ai_tools} />
      {data.ai_tools.length > 0 && <AiToolsCard tools={data.ai_tools} />}

      <Collapsible id="finance:subscriptions-active" title="Cobranças recorrentes">
        <p className="mb-3 text-xs text-slate-500">
          Detectadas pelo histórico: mesmo estabelecimento, valor parecido e intervalo regular
          (semanal, mensal ou anual). Ignore o que não for assinatura; renomeie para facilitar.
        </p>
        {active.length === 0 ? (
          <Empty>Nenhuma cobrança recorrente encontrada ainda.</Empty>
        ) : (
          <ChargeList charges={active} onUpdate={(key, body) => update.mutate({ key, body })} />
        )}
      </Collapsible>

      {others.length > 0 && (
        <Collapsible
          id="finance:subscriptions-inactive"
          title="Canceladas ou ignoradas"
          summary={`${others.length}`}
          defaultOpen={false}
        >
          <ChargeList charges={others} onUpdate={(key, body) => update.mutate({ key, body })} />
        </Collapsible>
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

function AiToolsCard({ tools }: { tools: AiTool[] }) {
  const months = tools[0]?.months.map((m) => m.month) ?? [];
  return (
    <Collapsible id="finance:subscriptions-ai" title="Ferramentas de IA">
      <p className="mb-3 text-xs text-slate-500">
        Tudo o que foi cobrado por ferramentas de IA, mês a mês, mesmo sem data fixa (créditos de
        API, várias cobranças no mês). A média usa os últimos 90 dias.
      </p>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-slate-500">
            <tr>
              <th className="py-2">Ferramenta</th>
              {months.map((m) => (
                <th key={m} className="text-right font-normal">
                  {formatShortMonth(m)}
                </th>
              ))}
              <th className="text-right">Média/mês</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {tools.map((tool) => (
              <tr key={tool.key}>
                <td className="py-2 font-medium">
                  {tool.name}
                  <span className="block text-xs font-normal text-slate-500">
                    {tool.charges} cobranças em 90 dias · última {formatDate(tool.last_date)}
                  </span>
                </td>
                {tool.months.map((m) => (
                  <td key={m.month} className="text-right text-slate-600 tabular-nums">
                    {m.cents ? formatBRL(m.cents) : "—"}
                  </td>
                ))}
                <td className="text-right font-medium text-violet-700 tabular-nums">
                  {formatBRL(tool.monthly_cents)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Collapsible>
  );
}
