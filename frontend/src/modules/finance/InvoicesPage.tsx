import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Button, Card, Empty } from "../../components/ui";
import { formatBRL, formatDate } from "../../lib/format";
import { api, type InvoiceReceipt, type InvoiceWeek, type Invoices } from "./api";
import { accountantText, originalAmount, weekLabel } from "./invoices";

/** Money received on Wise, week by week, to invoice and hand over to the accountant. */
export function InvoicesPage() {
  const qc = useQueryClient();
  const invoices = useQuery({ queryKey: ["invoices"], queryFn: api.invoices });
  const save = useMutation({
    mutationFn: (change: () => Promise<Invoices>) => change(),
    onSuccess: (data) => {
      qc.setQueryData(["invoices"], data);
      void qc.invalidateQueries({ queryKey: ["tasks"] });
    },
  });
  const data = invoices.data;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-slate-500">
        <p>Recebimentos da Wise por semana. Valores em reais pela PTAX do dia.</p>
        {data && (
          <label className="flex items-center gap-2">
            Controlar desde
            <input
              type="date"
              className="rounded-lg border border-slate-200 bg-white px-2 py-1.5"
              key={data.tracking_start}
              defaultValue={data.tracking_start}
              onChange={(e) => {
                const start = e.target.value;
                if (start >= "2000-01-01") save.mutate(() => api.setInvoicesStart(start));
              }}
            />
          </label>
        )}
      </div>
      {(invoices.error ?? save.error) && (
        <p className="text-sm text-rose-700">{(invoices.error ?? save.error)?.message}</p>
      )}
      {invoices.isLoading && <Empty>Carregando…</Empty>}
      {data?.weeks.length === 0 && (
        <Card>
          <Empty>Nada recebido na Wise desde {formatDate(data.tracking_start)}.</Empty>
        </Card>
      )}
      {data?.weeks.map((week) => (
        <WeekCard
          key={week.start}
          week={week}
          busy={save.isPending}
          onSave={(change) => save.mutate(change)}
        />
      ))}
    </div>
  );
}

function WeekCard({
  week,
  busy,
  onSave,
}: {
  week: InvoiceWeek;
  busy: boolean;
  onSave: (change: () => Promise<Invoices>) => void;
}) {
  const billable = week.receipts.some((r) => !r.skipped);
  const update = (body: { issued?: boolean; sent?: boolean }) =>
    onSave(() => api.updateInvoiceWeek(week.start, body));
  return (
    <Card
      title={
        <span className="flex flex-wrap items-center gap-2">
          {weekLabel(week)}
          <WeekBadge week={week} billable={billable} />
        </span>
      }
      action={<span className="font-semibold tabular-nums">{formatBRL(week.total_cents)}</span>}
    >
      <ul className="divide-y divide-slate-100">
        {week.receipts.map((r) => (
          <ReceiptRow
            key={r.transaction_id}
            receipt={r}
            isNew={week.late_count > 0 && !r.sent && !r.skipped}
            busy={busy}
            onSkip={(skipped) => onSave(() => api.skipInvoiceReceipt(r.transaction_id, skipped))}
          />
        ))}
      </ul>
      {billable && (
        <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-3 border-t border-slate-100 pt-4 text-sm">
          <Step
            label="Notas emitidas"
            checked={week.issued}
            busy={busy}
            onChange={(issued) => update({ issued })}
          />
          <Step
            label="Enviado ao contador"
            checked={week.sent_at !== null}
            busy={busy}
            onChange={(sent) => update({ sent })}
          />
          <div className="ml-auto">
            <CopyButton text={accountantText(week)} />
          </div>
        </div>
      )}
    </Card>
  );
}

function WeekBadge({ week, billable }: { week: InvoiceWeek; billable: boolean }) {
  if (!billable) return <Badge>sem nota</Badge>;
  if (week.sent_at) return <Badge tone="green">enviado em {formatDate(week.sent_at)}</Badge>;
  if (week.late_count > 0)
    return (
      <Badge tone="amber">
        {week.late_count === 1 ? "1 recebimento novo" : `${week.late_count} recebimentos novos`}
      </Badge>
    );
  if (week.issued) return <Badge tone="blue">falta enviar</Badge>;
  return <Badge tone="amber">emitir nota</Badge>;
}

function ReceiptRow({
  receipt,
  isNew,
  busy,
  onSkip,
}: {
  receipt: InvoiceReceipt;
  isNew: boolean;
  busy: boolean;
  onSkip: (skipped: boolean) => void;
}) {
  const original = originalAmount(receipt);
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5 text-sm">
      <span className="w-12 shrink-0 text-slate-500 tabular-nums">
        {formatDate(receipt.date).slice(0, 5)}
      </span>
      <span
        className={`min-w-40 flex-1 ${receipt.skipped ? "text-slate-400 line-through" : "text-slate-900"}`}
      >
        {receipt.description}
        {isNew && <span className="ml-2 text-xs font-medium text-amber-800">novo</span>}
      </span>
      <span className={`text-right tabular-nums ${receipt.skipped ? "text-slate-400" : ""}`}>
        {original && <span className="mr-3 text-slate-500">{original}</span>}
        {formatBRL(receipt.amount_cents)}
      </span>
      <button
        type="button"
        disabled={busy}
        title={receipt.skipped ? "Precisa de nota" : "Não precisa de nota"}
        className="ml-auto w-16 text-right text-xs text-teal-700 hover:underline disabled:opacity-50"
        onClick={() => onSkip(!receipt.skipped)}
      >
        {receipt.skipped ? "Incluir" : "Dispensar"}
      </button>
    </li>
  );
}

function Step({
  label,
  checked,
  busy,
  onChange,
}: {
  label: string;
  checked: boolean;
  busy: boolean;
  onChange: (value: boolean) => void;
}) {
  return (
    <label className="flex items-center gap-2 font-medium">
      <input
        type="checkbox"
        className="h-4 w-4 accent-teal-700"
        checked={checked}
        disabled={busy}
        onChange={(e) => onChange(e.target.checked)}
      />
      {label}
    </label>
  );
}

function CopyButton({ text }: { text: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setState("copied");
    } catch {
      setState("failed");
    }
    window.setTimeout(() => setState("idle"), 2000);
  };
  return (
    <Button variant="ghost" onClick={() => void copy()}>
      {{ idle: "Copiar resumo", copied: "Copiado", failed: "Não deu para copiar" }[state]}
    </Button>
  );
}
