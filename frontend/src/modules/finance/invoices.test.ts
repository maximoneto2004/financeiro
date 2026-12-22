import { describe, expect, it } from "vitest";
import type { InvoicePayer, InvoiceReceipt, InvoiceWeek } from "./api";
import { accountantText, weekLabel } from "./invoices";

const receipt = (over: Partial<InvoiceReceipt>): InvoiceReceipt => ({
  id: "tx-1",
  date: "2026-12-21",
  payer: "Example Client LLC",
  payer_key: "example client",
  amount_cents: 540_000,
  currency: "USD",
  original_amount_cents: 100_000,
  manual: false,
  note: null,
  skipped: false,
  sent: false,
  ...over,
});

const week: InvoiceWeek = {
  start: "2026-12-21",
  end: "2026-12-27",
  receipts: [
    receipt({}),
    receipt({
      currency: "BRL",
      original_amount_cents: null,
      amount_cents: 5_000,
      manual: true,
      note: "Banco X",
    }),
    receipt({ skipped: true, payer: "Own deposit", payer_key: "own deposit" }),
  ],
  total_cents: 545_000,
  issued: false,
  sent_at: null,
  late_count: 0,
};

const payer: InvoicePayer = {
  key: "example client",
  name: "Example Client LLC",
  legal_name: "Example Client LLC",
  tax_id: null,
  no_tax_id: true,
  street: "Example St",
  number: "100",
  district: "Suite 5",
  city: "Springfield",
  state: "XX",
  postal_code: "00000",
  country: "Estados Unidos",
  email: null,
  service: "Desenvolvimento de software",
  missing: [],
};

const lines = (text: string) => text.replace(/\u00a0/g, " ").split("\n");

describe("invoices", () => {
  it("labels the week", () => {
    expect(weekLabel(week)).toBe("21/12 a 27/12");
  });

  it("writes the complete message for the accountant", () => {
    expect(lines(accountantText(week, [payer]))).toEqual([
      "Olá! Estas são as notas fiscais desta semana (21/12/2026 a 27/12/2026).",
      "",
      "Cliente: Example Client LLC",
      "Recebimentos:",
      "- 21/12/2026: US$ 1.000,00 (R$ 5.400,00)",
      "- 21/12/2026: R$ 50,00, Banco X",
      "Dados para a nota:",
      "- Razão social: Example Client LLC",
      "- País: Estados Unidos",
      "- Identificação fiscal (NIF/EIN): não informada pelo cliente",
      "- Endereço: 100 Example St, Suite 5, Springfield, XX",
      "- Código postal: 00000",
      "- Serviço: Desenvolvimento de software",
      "",
      "Total da semana: R$ 5.450,00",
      "Valores em moeda estrangeira convertidos pela PTAX de venda do dia.",
    ]);
  });

  it("puts the number after the street in Brazil", () => {
    const text = accountantText(week, [{ ...payer, country: "Brasil", district: "Centro" }]);
    expect(text).toContain("Endereço: Example St, 100, Centro, Springfield, XX");
  });

  it("leaves out details not filled in yet and the PTAX note when all is in reais", () => {
    const brlOnly = { ...week, receipts: [week.receipts[1]], total_cents: 5_000 };
    const text = accountantText(brlOnly, []);
    expect(text).not.toContain("Dados para a nota");
    expect(text).not.toContain("PTAX");
  });
});
