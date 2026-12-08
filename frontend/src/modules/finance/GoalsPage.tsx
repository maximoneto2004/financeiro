import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ProgressBar } from "../../components/Progress";
import { Collapsible, Badge, Button, Empty } from "../../components/ui";
import { paddedDomain } from "../../lib/chartTheme";
import { formatBRL, formatCompactBRL, formatDate } from "../../lib/format";
import { centsToInput, parseMoney } from "../../lib/money";
import { api, type GoalsOverview, type Owner } from "./api";

const input = "rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm";
const LEVEL_ICONS = ["🥉", "🥈", "🥇", "💎", "🚀", "👑"];

export function GoalsPage({ owner }: { owner: Owner }) {
  const goals = useQuery({ queryKey: ["goals", owner], queryFn: () => api.goals(owner) });
  const data = goals.data;
  if (!data)
    return <Empty>{goals.isError ? "Não consegui carregar as metas." : "Carregando…"}</Empty>;
  return (
    <div className="space-y-6">
      <NetWorthCard data={data} />
      <div className="grid gap-6 lg:grid-cols-2">
        <MonthlyGoalCard data={data} />
        <FundsCard data={data} />
      </div>
      <AssetsCard />
    </div>
  );
}

function useInvalidateGoals() {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: ["goals"] });
    void queryClient.invalidateQueries({ queryKey: ["assets"] });
  };
}

function NetWorthCard({ data }: { data: GoalsOverview }) {
  const nw = data.net_worth;
  const invalidate = useInvalidateGoals();
  const [name, setName] = useState("");
  const [target, setTarget] = useState("");
  const create = useMutation({
    mutationFn: api.createNetWorthGoal,
    onSuccess: () => {
      setName("");
      setTarget("");
      invalidate();
    },
  });
  const remove = useMutation({ mutationFn: api.deleteNetWorthGoal, onSuccess: invalidate });
  const cents = parseMoney(target);
  const history = nw.history.map(([day, value]) => ({ day: formatDate(day).slice(0, 5), value }));

  return (
    <Collapsible
      id="finance:networth"
      summary={formatBRL(nw.value_cents)}
      title="Patrimônio e níveis"
    >
      <div className="grid gap-6 lg:grid-cols-3">
        <div>
          <p className="text-sm text-slate-500">Patrimônio hoje</p>
          <p className="text-3xl font-bold tabular-nums">{formatBRL(nw.value_cents)}</p>
          <p className="mt-1 text-xs text-slate-500">
            contas {formatBRL(nw.accounts_cents)} + outros bens {formatBRL(nw.assets_cents)}
          </p>
          <p className="mt-4 text-sm">
            <span className="text-2xl">{LEVEL_ICONS[Math.max(0, nw.level - 1)] ?? "🌱"}</span>{" "}
            <strong>Nível {nw.level}</strong>
            {nw.next_goal ? (
              <span className="text-slate-600">
                {" "}
                · faltam {formatBRL(Math.max(0, nw.next_goal.target_cents - nw.value_cents))} para “
                {nw.next_goal.name}”
              </span>
            ) : nw.goals.length ? (
              <span className="text-slate-600"> · todas as metas batidas! Crie a próxima.</span>
            ) : null}
          </p>
        </div>
        <div className="space-y-4 lg:col-span-2">
          {nw.goals.map((goal, index) => (
            <div key={goal.id}>
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium">
                  {goal.achieved_at ? (LEVEL_ICONS[index] ?? "🏅") : "🔒"} {goal.name} ·{" "}
                  {formatBRL(goal.target_cents)}
                </span>
                <span className="flex items-center gap-2">
                  {goal.achieved_at ? (
                    <Badge tone="green">batida em {formatDate(goal.achieved_at)}</Badge>
                  ) : (
                    <span className="text-xs text-slate-500">{goal.share}%</span>
                  )}
                  <button
                    type="button"
                    className="text-xs text-slate-400 hover:text-rose-600"
                    onClick={() => remove.mutate(goal.id)}
                    aria-label={`Remover ${goal.name}`}
                  >
                    ✕
                  </button>
                </span>
              </div>
              <ProgressBar
                share={goal.achieved_at ? 100 : goal.share}
                tone={goal.achieved_at ? "teal" : "sky"}
                className="mt-1.5"
              />
            </div>
          ))}
          <form
            className="flex flex-wrap items-end gap-2 pt-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (name && cents) create.mutate({ name, target_cents: cents });
            }}
          >
            <input
              className={input}
              placeholder="Nova meta (ex.: Quarta meta)"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <input
              className={`${input} w-32`}
              placeholder="50 mil"
              value={target}
              onChange={(e) => setTarget(e.target.value)}
            />
            <Button type="submit" variant="ghost" disabled={!name || !cents}>
              Adicionar meta
            </Button>
          </form>
        </div>
      </div>
      {history.length > 1 && (
        <div className="mt-6 h-48" role="img" aria-label="Evolução do patrimônio">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={history} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="day" tick={{ fill: "#64748b", fontSize: 11 }} tickLine={false} />
              <YAxis
                domain={paddedDomain(history.map((h) => h.value))}
                tickCount={4}
                allowDecimals={false}
                tickFormatter={formatCompactBRL}
                tick={{ fill: "#64748b", fontSize: 11 }}
                tickLine={false}
                axisLine={false}
                width={56}
              />
              <Tooltip formatter={(value) => formatBRL(Number(value))} />
              <Area
                type="monotone"
                dataKey="value"
                name="Patrimônio"
                stroke="#257de0"
                strokeWidth={2}
                fill="#257de0"
                fillOpacity={0.12}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </Collapsible>
  );
}

function MonthlyGoalCard({ data }: { data: GoalsOverview }) {
  const m = data.monthly;
  const invalidate = useInvalidateGoals();
  const [editing, setEditing] = useState(false);
  const [maxSpend, setMaxSpend] = useState(centsToInput(m.max_spend_cents));
  const [save, setSave] = useState(centsToInput(m.save_target_cents));
  const mutation = useMutation({
    mutationFn: api.setMonthlyGoal,
    onSuccess: () => {
      setEditing(false);
      invalidate();
    },
  });

  return (
    <Collapsible
      id="finance:monthly-goals"
      title="Metas do mês"
      action={
        <Button variant="ghost" onClick={() => setEditing(!editing)}>
          {editing ? "Cancelar" : "Definir"}
        </Button>
      }
    >
      {editing ? (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            mutation.mutate({
              max_spend_cents: parseMoney(maxSpend),
              save_target_cents: parseMoney(save),
            });
          }}
        >
          <label className="flex flex-col gap-1 text-xs text-slate-500">
            Gastar no máximo por mês
            <input
              className={input}
              value={maxSpend}
              onChange={(e) => setMaxSpend(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-xs text-slate-500">
            Guardar por mês (entradas − gastos)
            <input className={input} value={save} onChange={(e) => setSave(e.target.value)} />
          </label>
          <Button type="submit">Salvar para todos os meses</Button>
        </form>
      ) : (
        <div className="space-y-5 text-sm">
          <div>
            <p className="flex justify-between">
              <span>Gastos</span>
              <span className="tabular-nums">
                {formatBRL(m.spent_cents)}
                {m.max_spend_cents !== null && ` de ${formatBRL(m.max_spend_cents)}`}
              </span>
            </p>
            {m.spend_share !== null ? (
              <ProgressBar
                share={m.spend_share}
                tone={m.spend_share > 100 ? "rose" : m.spend_share >= 80 ? "amber" : "teal"}
                className="mt-1.5"
              />
            ) : (
              <p className="text-xs text-slate-500">Sem limite de gastos definido.</p>
            )}
          </div>
          <div>
            <p className="flex justify-between">
              <span>Guardado</span>
              <span className="tabular-nums">
                {formatBRL(m.saved_cents)}
                {m.save_target_cents !== null && ` de ${formatBRL(m.save_target_cents)}`}
              </span>
            </p>
            {m.save_share !== null ? (
              <ProgressBar share={m.save_share} tone="sky" className="mt-1.5" />
            ) : (
              <p className="text-xs text-slate-500">Sem meta de quanto guardar.</p>
            )}
            {m.save_share !== null && m.save_share >= 100 && (
              <p className="mt-1 text-xs text-emerald-700">🎉 Meta de guardar batida este mês!</p>
            )}
          </div>
        </div>
      )}
    </Collapsible>
  );
}

function FundsCard({ data }: { data: GoalsOverview }) {
  const invalidate = useInvalidateGoals();
  const [name, setName] = useState("");
  const [target, setTarget] = useState("");
  const [moving, setMoving] = useState<number | null>(null);
  const [amount, setAmount] = useState("");
  const create = useMutation({
    mutationFn: api.createFund,
    onSuccess: () => {
      setName("");
      setTarget("");
      invalidate();
    },
  });
  const move = useMutation({
    mutationFn: ({ id, cents }: { id: number; cents: number }) => api.addFundMovement(id, cents),
    onSuccess: () => {
      setMoving(null);
      setAmount("");
      invalidate();
    },
  });
  const remove = useMutation({ mutationFn: api.deleteFund, onSuccess: invalidate });

  return (
    <Collapsible
      id="finance:funds"
      summary={formatBRL(data.funds.reduce((sum, f) => sum + f.balance_cents, 0))}
      title="Reservas e fundos"
    >
      {data.funds.length === 0 && (
        <p className="mb-3 text-sm text-slate-500">
          Separe dinheiro por objetivo: reserva de emergência, viagem, equipamento…
        </p>
      )}
      <ul className="space-y-4 text-sm">
        {data.funds.map((fund) => (
          <li key={fund.id}>
            <div className="flex items-center justify-between">
              <span className="font-medium">
                {fund.icon ?? "💰"} {fund.name}
              </span>
              <span className="tabular-nums">
                {formatBRL(fund.balance_cents)}
                {fund.target_cents ? ` de ${formatBRL(fund.target_cents)}` : ""}
              </span>
            </div>
            {fund.share !== null && <ProgressBar share={fund.share} className="mt-1.5" />}
            {moving === fund.id ? (
              <form
                className="mt-2 flex gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  const cents = parseMoney(amount);
                  if (cents) move.mutate({ id: fund.id, cents });
                }}
              >
                <input
                  autoFocus
                  className={`${input} w-40`}
                  placeholder="300 ou -50 (saque)"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                />
                <Button type="submit">Lançar</Button>
                <Button variant="ghost" onClick={() => setMoving(null)}>
                  Cancelar
                </Button>
                {move.error && (
                  <span className="self-center text-xs text-rose-600">{move.error.message}</span>
                )}
              </form>
            ) : (
              <div className="mt-1 flex gap-3 text-xs">
                <button type="button" className="text-teal-700" onClick={() => setMoving(fund.id)}>
                  + depositar / sacar
                </button>
                <button
                  type="button"
                  className="text-slate-400 hover:text-rose-600"
                  onClick={() => remove.mutate(fund.id)}
                >
                  remover
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
      <form
        className="mt-4 flex flex-wrap gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (name) create.mutate({ name, target_cents: parseMoney(target) });
        }}
      >
        <input
          className={input}
          placeholder="Nova reserva"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <input
          className={`${input} w-32`}
          placeholder="Objetivo (opcional)"
          value={target}
          onChange={(e) => setTarget(e.target.value)}
        />
        <Button type="submit" variant="ghost" disabled={!name}>
          Criar
        </Button>
      </form>
    </Collapsible>
  );
}

function AssetsCard() {
  const invalidate = useInvalidateGoals();
  const assets = useQuery({ queryKey: ["assets"], queryFn: api.assets });
  const [name, setName] = useState("");
  const [value, setValue] = useState("");
  const create = useMutation({
    mutationFn: api.createAsset,
    onSuccess: () => {
      setName("");
      setValue("");
      invalidate();
    },
  });
  const update = useMutation({
    mutationFn: ({ id, name, cents }: { id: number; name: string; cents: number }) =>
      api.updateAsset(id, { name, value_cents: cents }),
    onSuccess: invalidate,
  });
  const remove = useMutation({ mutationFn: api.deleteAsset, onSuccess: invalidate });

  return (
    <Collapsible id="finance:assets" defaultOpen={false} title="Outros bens (entram no patrimônio)">
      <p className="mb-3 text-xs text-slate-500">
        Investimentos em outras corretoras, dinheiro guardado, carro… Os saldos das contas
        sincronizadas já entram sozinhos.
      </p>
      <ul className="divide-y divide-slate-100 text-sm">
        {assets.data?.map((asset) => (
          <li key={asset.id} className="flex items-center justify-between gap-3 py-2">
            <span>{asset.name}</span>
            <span className="flex items-center gap-3">
              <input
                className={`${input} w-36 text-right`}
                defaultValue={centsToInput(asset.value_cents)}
                onBlur={(e) => {
                  const cents = parseMoney(e.target.value);
                  if (cents !== null && cents !== asset.value_cents)
                    update.mutate({ id: asset.id, name: asset.name, cents });
                }}
              />
              <button
                type="button"
                className="text-xs text-slate-400 hover:text-rose-600"
                onClick={() => remove.mutate(asset.id)}
              >
                remover
              </button>
            </span>
          </li>
        ))}
      </ul>
      <form
        className="mt-3 flex flex-wrap gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          const cents = parseMoney(value);
          if (name && cents !== null) create.mutate({ name, value_cents: cents });
        }}
      >
        <input
          className={input}
          placeholder="Nome"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <input
          className={`${input} w-36`}
          placeholder="Valor"
          value={value}
          onChange={(e) => setValue(e.target.value)}
        />
        <Button type="submit" variant="ghost" disabled={!name || parseMoney(value) === null}>
          Adicionar
        </Button>
      </form>
    </Collapsible>
  );
}
