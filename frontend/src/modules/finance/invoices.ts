import { formatBRL, formatDate, formatMoney } from "../../lib/format";
import type { InvoicePayer, InvoiceReceipt, InvoiceWeek } from "./api";

/** "2026-12-21".."2026-12-27" -> "21/12 a 27/12". */
export function weekLabel(week: Pick<InvoiceWeek, "start" | "end">): string {
  return `${formatDate(week.start).slice(0, 5)} a ${formatDate(week.end).slice(0, 5)}`;
}

export function originalAmount(r: InvoiceReceipt): string | null {
  return r.original_amount_cents === null ? null : formatMoney(r.original_amount_cents, r.currency);
}

const inBrazil = (country: string | null) =>
  ["brasil", "brazil", "br"].includes((country ?? "").trim().toLowerCase());

/** "Rua Exemplo, 100, Centro" in Brazil; "100 Example St, Suite 5" abroad. */
function address(p: InvoicePayer): string {
  const join = (parts: (string | null)[], sep: string) => parts.filter(Boolean).join(sep);
  const street = inBrazil(p.country)
    ? join([p.street, p.number], ", ")
    : join([p.number, p.street], " ");
  return join([street, p.district, p.city, p.state], ", ");
}

/** The client's details as lines, leaving out what is still blank. */
function payerLines(payer: InvoicePayer): string[] {
  const fields: [string, string | null][] = [
    ["Razão social", payer.legal_name],
    ["País", payer.country],
    [
      "Identificação fiscal (NIF/EIN)",
      payer.tax_id ?? (payer.no_tax_id ? "não informada pelo cliente" : null),
    ],
    ["Endereço", address(payer) || null],
    ["Código postal", payer.postal_code],
    ["E-mail", payer.email],
    ["Serviço", payer.service],
  ];
  return fields.filter(([, value]) => value).map(([label, value]) => `${label}: ${value}`);
}

/** Complete message for the accountant: the week's receipts by client and the client's details. */
export function accountantText(week: InvoiceWeek, payers: InvoicePayer[]): string {
  const billable = week.receipts.filter((r) => !r.skipped);
  const keys = [...new Set(billable.map((r) => r.payer_key))];
  const blocks = keys.map((key) => {
    const receipts = billable.filter((r) => r.payer_key === key);
    const payer = payers.find((p) => p.key === key);
    const details = payer ? payerLines(payer) : [];
    return [
      `Cliente: ${payer?.legal_name ?? receipts[0].payer}`,
      "Recebimentos:",
      ...receipts.map((r) => {
        const original = originalAmount(r);
        const brl = formatBRL(r.amount_cents);
        return `- ${formatDate(r.date)}: ${original ? `${original} (${brl})` : brl}${r.note ? `, ${r.note}` : ""}`;
      }),
      ...(details.length ? ["Dados para a nota:", ...details.map((d) => `- ${d}`)] : []),
    ].join("\n");
  });
  const total = [`Total da semana: ${formatBRL(week.total_cents)}`];
  if (billable.some((r) => r.original_amount_cents !== null))
    total.push("Valores em moeda estrangeira convertidos pela PTAX de venda do dia.");
  return [
    `Olá! Estas são as notas fiscais desta semana (${formatDate(week.start)} a ${formatDate(week.end)}).`,
    ...blocks,
    total.join("\n"),
  ].join("\n\n");
}
