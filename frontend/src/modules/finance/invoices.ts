import { formatBRL, formatDate, formatMoney } from "../../lib/format";
import type { InvoiceReceipt, InvoiceWeek } from "./api";

/** "2026-12-21".."2026-12-27" -> "21/12 a 27/12". */
export function weekLabel(week: Pick<InvoiceWeek, "start" | "end">): string {
  return `${formatDate(week.start).slice(0, 5)} a ${formatDate(week.end).slice(0, 5)}`;
}

export function originalAmount(r: InvoiceReceipt): string | null {
  return r.original_amount_cents === null ? null : formatMoney(r.original_amount_cents, r.currency);
}

/** Plain text with what needs an invoice, ready to paste in a message to the accountant. */
export function accountantText(week: InvoiceWeek): string {
  const lines = week.receipts
    .filter((r) => !r.skipped)
    .map((r) => {
      const original = originalAmount(r);
      const brl = formatBRL(r.amount_cents);
      return `${formatDate(r.date)} | ${r.description} | ${original ? `${original} (${brl})` : brl}`;
    });
  return [
    `Recebimentos na Wise de ${formatDate(week.start)} a ${formatDate(week.end)}`,
    ...lines,
    `Total: ${formatBRL(week.total_cents)}`,
    "Valores em reais convertidos pela PTAX do dia.",
  ].join("\n");
}
