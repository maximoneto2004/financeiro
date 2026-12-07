import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Button, Card, Empty } from "../../components/ui";
import { formatDate, formatDateTime } from "../../lib/format";
import { hubApi, type ReportKind, type ReportsInfo } from "./api";

const kinds: { kind: ReportKind; label: string; about: string }[] = [
  {
    kind: "daily",
    label: "Diário",
    about: "Gastos e entradas do dia, movimentações, ritmo do mês, alertas de orçamento e iFood.",
  },
  {
    kind: "weekly",
    label: "Semanal",
    about:
      "A semana por categoria, maiores gastos, comparação com a semana anterior e as cobranças da próxima semana.",
  },
  {
    kind: "monthly",
    label: "Mensal",
    about:
      "Fechamento do mês: entradas, gastos, PF × PJ, orçamentos, renda em dólar, assinaturas e IA, patrimônio e metas.",
  },
];

const weekdays: Record<string, string> = {
  mon: "Toda segunda",
  tue: "Toda terça",
  wed: "Toda quarta",
  thu: "Toda quinta",
  fri: "Toda sexta",
  sat: "Todo sábado",
  sun: "Todo domingo",
};

function schedule(info: ReportsInfo, kind: ReportKind): string {
  if (!info.auto.includes(kind)) return "Automático desligado (REPORTS_AUTO no .env)";
  if (kind === "daily") return `Todo dia às ${info.daily_hour}h`;
  if (kind === "weekly")
    return `${weekdays[info.weekly_day] ?? info.weekly_day} às ${info.weekly_hour}h`;
  return `Dia ${info.monthly_day} às ${info.monthly_hour}h (mês anterior)`;
}

const statusBadge = {
  saved: { label: "salvo", tone: "slate" },
  sent: { label: "enviado no WhatsApp", tone: "green" },
  error: { label: "erro", tone: "red" },
} as const;

/** Reference date for the monthly report: the 1st of this month means "last closed month". */
function monthlyRef(choice: "closed" | "current"): string {
  const now = new Date();
  const day = choice === "closed" ? 1 : now.getDate();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(day)}`;
}

export function ReportsPage() {
  const queryClient = useQueryClient();
  const [month, setMonth] = useState<"closed" | "current">("closed");
  const info = useQuery({ queryKey: ["reports"], queryFn: hubApi.reports });
  const generate = useMutation({
    mutationFn: ({ kind, send }: { kind: ReportKind; send: boolean }) =>
      hubApi.generateReport(kind, send, kind === "monthly" ? monthlyRef(month) : undefined),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["reports"] }),
  });
  const data = info.data;
  if (!data)
    return <Empty>{info.isError ? "Não consegui carregar os relatórios." : "Carregando…"}</Empty>;

  return (
    <div className="space-y-6">
      {!data.whatsapp_configured && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          O envio pelo WhatsApp ainda não está configurado. Os PDFs são gerados e guardados no seu
          computador (pasta <code>data/reports</code>). Para receber no WhatsApp, preencha{" "}
          <code>UAZAPI_BASE_URL</code>, <code>UAZAPI_TOKEN</code> e{" "}
          <code>WHATSAPP_REPORT_NUMBER</code> no <code>.env</code> e reinicie.
        </div>
      )}
      <div className="grid gap-4 lg:grid-cols-3">
        {kinds.map(({ kind, label, about }) => (
          <Card key={kind} title={label}>
            <p className="text-sm text-slate-600">{about}</p>
            <p className="mt-2 text-xs text-slate-500">{schedule(data, kind)}</p>
            {kind === "monthly" && (
              <select
                aria-label="Mês do relatório"
                className="mt-3 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm"
                value={month}
                onChange={(e) => setMonth(e.target.value as "closed" | "current")}
              >
                <option value="closed">Mês passado (fechado)</option>
                <option value="current">Mês atual (até hoje)</option>
              </select>
            )}
            <div className="mt-4 flex flex-wrap gap-2">
              <a
                href={hubApi.previewUrl(kind, kind === "monthly" ? monthlyRef(month) : undefined)}
                target="_blank"
                rel="noreferrer"
                className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Ver prévia
              </a>
              <Button
                disabled={generate.isPending}
                onClick={() => generate.mutate({ kind, send: data.whatsapp_configured })}
              >
                {data.whatsapp_configured ? "Gerar e enviar" : "Gerar e salvar"}
              </Button>
            </div>
          </Card>
        ))}
      </div>
      {generate.error && <p className="text-sm text-rose-600">{generate.error.message}</p>}

      <Card title="Histórico">
        {data.runs.length === 0 ? (
          <Empty>Nenhum relatório gerado ainda.</Empty>
        ) : (
          <ul className="divide-y divide-slate-100 text-sm">
            {data.runs.map((run) => (
              <li key={run.id} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
                <div>
                  <p className="flex items-center gap-2 font-medium">
                    {kinds.find((k) => k.kind === run.kind)?.label} · {formatDate(run.period_start)}
                    <Badge tone={statusBadge[run.status].tone}>
                      {statusBadge[run.status].label}
                    </Badge>
                  </p>
                  <p className="text-xs text-slate-500">
                    {formatDateTime(run.created_at)} ·{" "}
                    {run.trigger === "schedule" ? "automático" : "manual"}
                    {run.error && <span className="text-rose-600"> · {run.error}</span>}
                  </p>
                </div>
                {run.has_file && (
                  <a
                    className="text-sm text-teal-700"
                    href={hubApi.pdfUrl(run.id)}
                    target="_blank"
                    rel="noreferrer"
                  >
                    abrir PDF
                  </a>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
