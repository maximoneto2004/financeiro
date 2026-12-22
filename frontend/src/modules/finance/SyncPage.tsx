import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Badge, Button, Card, Empty } from "../../components/ui";
import { api, type Account, type SyncRun } from "./api";
import { formatBRL, formatDate, formatDateTime, formatMoney } from "../../lib/format";

const runStatus: Record<SyncRun["status"], { label: string; tone: string }> = {
  running: { label: "Rodando", tone: "blue" },
  success: { label: "Sucesso", tone: "green" },
  partial: { label: "Parcial", tone: "amber" },
  error: { label: "Erro", tone: "red" },
  skipped: { label: "Sem novidades", tone: "slate" },
};

const accountTypeLabel: Record<Account["type"], string> = {
  checking: "Conta corrente",
  credit_card: "Cartão de crédito",
  savings: "Poupança",
};

export function SyncPage() {
  const queryClient = useQueryClient();
  const status = useQuery({ queryKey: ["sync-status"], queryFn: api.syncStatus });
  const accounts = useQuery({ queryKey: ["accounts", "all"], queryFn: () => api.accounts("all") });
  const sync = useMutation({
    mutationFn: api.syncNow,
    onSettled: () => queryClient.invalidateQueries(),
  });
  const updateAccount = useMutation({
    mutationFn: ({ id, owner }: { id: number; owner: "PF" | "PJ" }) =>
      api.updateAccount(id, { owner_type: owner }),
    onSuccess: () => queryClient.invalidateQueries(),
  });

  const data = status.data;

  return (
    <div className="space-y-6">
      <Card
        title="Meu Pluggy (Open Finance)"
        action={
          <Button disabled={!data?.configured || sync.isPending} onClick={() => sync.mutate()}>
            {sync.isPending ? "Sincronizando…" : "Sincronizar agora"}
          </Button>
        }
      >
        {data && !data.configured && (
          <p className="text-sm text-slate-600">
            Ainda não configurado. Preencha <code>PLUGGY_CLIENT_ID</code>,{" "}
            <code>PLUGGY_CLIENT_SECRET</code> e <code>PLUGGY_ITEM_IDS</code> no arquivo{" "}
            <code>.env</code> e reinicie o sistema.
          </p>
        )}
        {data?.configured && (
          <dl className="grid gap-4 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-slate-500">Última sincronização com sucesso</dt>
              <dd className="font-medium">{formatDateTime(data.last_success_at)}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Próxima automática</dt>
              <dd className="font-medium">
                {data.scheduler_enabled
                  ? formatDateTime(data.next_run_at)
                  : "Agendamento desligado"}
              </dd>
            </div>
            <div>
              <dt className="text-slate-500">Conexões configuradas</dt>
              <dd className="font-medium">{data.item_count}</dd>
            </div>
          </dl>
        )}
        {sync.data && (
          <p className="mt-4 rounded-lg bg-slate-50 px-3 py-2 text-sm">
            <Badge tone={runStatus[sync.data.status].tone}>
              {runStatus[sync.data.status].label}
            </Badge>{" "}
            {sync.data.message}
          </p>
        )}
        {sync.error && (
          <p className="mt-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">
            {sync.error.message}
          </p>
        )}
        <p className="mt-4 text-xs text-slate-500">
          A Pluggy atualiza seus dados cerca de 1 vez a cada 24 horas. Se nada mudou desde a última
          sincronização, o botão não busca de novo.
        </p>
      </Card>

      <WiseCard />
      <InterCard />

      {!!data?.items.length && (
        <Card title="Conexões">
          <ul className="divide-y divide-slate-100 text-sm">
            {data.items.map((item) => (
              <li key={item.item_id} className="py-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-medium">
                      {item.connector_name ?? "Conexão"}{" "}
                      <span className="font-mono text-xs text-slate-400">
                        {item.item_id.slice(0, 8)}…
                      </span>
                    </p>
                    <p className="text-xs text-slate-500">
                      Última sincronização daqui: {formatDateTime(item.last_synced_at)}
                      {item.last_updated_at &&
                        ` · atualizada na Pluggy em ${formatDateTime(item.last_updated_at)}`}
                      {item.consent_expires_at &&
                        ` · autorização até ${formatDate(item.consent_expires_at)}`}
                    </p>
                  </div>
                  {item.expired ? (
                    <Badge tone="red">Autorização expirada</Badge>
                  ) : item.last_error ? (
                    <Badge tone="red">Erro</Badge>
                  ) : item.expires_soon ? (
                    <Badge tone="amber">Vence em breve</Badge>
                  ) : (
                    <Badge tone="green">OK</Badge>
                  )}
                </div>
                {item.last_error && (
                  <p className="mt-2 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">
                    {item.last_error}
                  </p>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}

      <Card title="Contas">
        <p className="mb-3 text-xs text-slate-500">
          PF ou PJ é detectado pelo CPF/CNPJ da conta. Se errar, corrija aqui; a escolha fica
          valendo nas próximas sincronizações.
        </p>
        <ul className="divide-y divide-slate-100 text-sm">
          {accounts.data?.map((account) => (
            <li
              key={account.id}
              className="flex flex-wrap items-center justify-between gap-3 py-2.5"
            >
              <div>
                <p className="font-medium">{account.name}</p>
                <p className="text-xs text-slate-500">
                  {account.institution} · {accountTypeLabel[account.type]}
                  {account.balance_cents !== null && ` · saldo ${formatBRL(account.balance_cents)}`}
                  {account.currency !== "BRL" &&
                    account.balance_original_cents !== null &&
                    ` (${formatMoney(account.balance_original_cents, account.currency)} pela PTAX)`}
                </p>
              </div>
              <select
                value={account.owner_type}
                onChange={(event) =>
                  updateAccount.mutate({
                    id: account.id,
                    owner: event.target.value as "PF" | "PJ",
                  })
                }
                className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-sm"
              >
                <option value="PF">PF</option>
                <option value="PJ">PJ</option>
              </select>
            </li>
          ))}
        </ul>
        {accounts.data?.length === 0 && <Empty>Nenhuma conta ainda.</Empty>}
      </Card>

      <Card title="Histórico de sincronizações">
        {data?.runs.length ? (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-500">
                <th className="py-2 font-medium">Início</th>
                <th className="py-2 font-medium">Status</th>
                <th className="py-2 text-right font-medium">Conexões</th>
                <th className="py-2 text-right font-medium">Novas</th>
                <th className="py-2 pl-4 font-medium">Detalhe</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.runs.map((run) => (
                <tr key={run.id}>
                  <td className="py-2 whitespace-nowrap tabular-nums">
                    {formatDateTime(run.started_at)}
                  </td>
                  <td className="py-2">
                    <Badge tone={runStatus[run.status].tone}>{runStatus[run.status].label}</Badge>
                  </td>
                  <td className="py-2 text-right tabular-nums">{run.items_synced}</td>
                  <td className="py-2 text-right tabular-nums">{run.new_transactions}</td>
                  <td className="py-2 pl-4 text-xs text-slate-500">{run.error}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <Empty>Nenhuma sincronização ainda.</Empty>
        )}
      </Card>
    </div>
  );
}

/** Wise through its API (read-only token): only shown once WISE_API_TOKEN is in the .env. */
function WiseCard() {
  const queryClient = useQueryClient();
  const status = useQuery({ queryKey: ["wise-status"], queryFn: api.wiseStatus });
  const sync = useMutation({
    mutationFn: api.wiseSync,
    onSettled: () => queryClient.invalidateQueries(),
  });
  const data = status.data;
  if (!data?.configured) return null;
  return (
    <Card
      title="Wise (API)"
      action={
        <Button disabled={sync.isPending} onClick={() => sync.mutate()}>
          {sync.isPending ? "Lendo…" : "Ler agora"}
        </Button>
      }
    >
      <p className="text-sm text-slate-600">
        Última leitura: {data.last_at ? formatDateTime(data.last_at) : "nunca"}
        {data.last_new !== null && ` · ${data.last_new} novas`}
        {data.last_accounts !== null && ` · ${data.last_accounts} saldos`}
      </p>
      {(sync.error || data.last_error) && (
        <p className="mt-2 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">
          {sync.error?.message ?? data.last_error}
        </p>
      )}
      <p className="mt-3 text-xs text-slate-500">
        Lê saldos e movimentações a cada poucas horas (WISE_SYNC_HOURS), só leitura. Valores em
        dólar entram em reais pela PTAX do dia, ou pelo valor em reais que a Wise mostra.
      </p>
    </Card>
  );
}

/** Inter PJ through the bank's own API: only shown once INTER_* is filled in the .env. */
function InterCard() {
  const queryClient = useQueryClient();
  const status = useQuery({ queryKey: ["inter-status"], queryFn: api.interStatus });
  const sync = useMutation({
    mutationFn: api.interSync,
    onSettled: () => queryClient.invalidateQueries(),
  });
  const data = status.data;
  if (!data?.configured) return null;
  return (
    <Card
      title="Inter PJ (API do banco)"
      action={
        <Button disabled={sync.isPending} onClick={() => sync.mutate()}>
          {sync.isPending ? "Lendo extrato…" : "Ler extrato agora"}
        </Button>
      }
    >
      <p className="text-sm text-slate-600">
        Última leitura: {data.last_at ? formatDateTime(data.last_at) : "nunca"}
        {data.last_new !== null && ` · ${data.last_new} novas`}
      </p>
      {(sync.error || data.last_error) && (
        <p className="mt-2 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">
          {sync.error?.message ?? data.last_error}
        </p>
      )}
      <p className="mt-3 text-xs text-slate-500">
        Lido junto com a sincronização diária. Usa o certificado da conta PJ (INTER_* no .env).
      </p>
    </Card>
  );
}
