import { describe, expect, it } from "vitest";
import type { InvoiceReceipt, InvoiceWeek } from "./api";
import { accountantText, weekLabel } from "./invoices";

const receipt = (over: Partial<InvoiceReceipt>): InvoiceReceipt => ({
  transaction_id: 1,
  date: "2026-12-21",
  description: "Example Client LLC",
  amount_cents: 540_000,
  currency: "USD",
  original_amount_cents: 100_000,
  skipped: false,
  sent: false,
  ...over,
});

const week: InvoiceWeek = {
  start: "2026-12-21",
  end: "2026-12-27",
  receipts: [
    receipt({}),
    receipt({ currency: "BRL", original_amount_cents: null, amount_cents: 5_000 }),
    receipt({ skipped: true, description: "Own deposit" }),
  ],
  total_cents: 545_000,
  issued: false,
  sent_at: null,
  late_count: 0,
};

describe("invoices", () => {
  it("labels the week", () => {
    expect(weekLabel(week)).toBe("21/12 a 27/12");
  });

  it("lists what needs an invoice for the accountant", () => {
    expect(
      accountantText(week)
        .replace(/\u00a0/g, " ")
        .split("\n"),
    ).toEqual([
      "Recebimentos na Wise de 21/12/2026 a 27/12/2026",
      "21/12/2026 | Example Client LLC | US$ 1.000,00 (R$ 5.400,00)",
      "21/12/2026 | Example Client LLC | R$ 50,00",
      "Total: R$ 5.450,00",
      "Valores em reais convertidos pela PTAX do dia.",
    ]);
  });
});
