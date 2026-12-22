import { useState, type ReactNode } from "react";
import { Badge, Button, Card, Chevron } from "../../components/ui";
import { toISODate } from "../../lib/dates";
import { parseMoney } from "../../lib/money";
import type { InvoicePayer, PayerInput } from "./api";

const input = "mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm";

function Field({
  label,
  className = "",
  children,
}: {
  label: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <label className={`block text-xs text-slate-500 ${className}`}>
      {label}
      {children}
    </label>
  );
}

/** Money paid into an account the hub does not read. Only for invoices, never income. */
export function AddReceiptForm({
  payers,
  busy,
  onAdd,
}: {
  payers: string[];
  busy: boolean;
  onAdd: (body: {
    date: string;
    payer: string;
    amount_cents: number;
    currency: string;
    note: string | null;
  }) => void;
}) {
  const [form, setForm] = useState({
    date: toISODate(new Date()),
    payer: payers[0] ?? "",
    amount: "",
    currency: "BRL",
    note: "",
  });
  const cents = parseMoney(form.amount);
  const valid = form.date && form.payer.trim() && cents !== null && cents > 0;
  return (
    <Card title="Adicionar recebimento">
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (valid)
            onAdd({
              date: form.date,
              payer: form.payer.trim(),
              amount_cents: cents,
              currency: form.currency,
              note: form.note.trim() || null,
            });
        }}
      >
        <Field label="Data">
          <input
            type="date"
            className={input}
            value={form.date}
            onChange={(e) => setForm({ ...form, date: e.target.value })}
          />
        </Field>
        <Field label="Quem pagou" className="min-w-52 flex-1">
          <input
            className={input}
            list="invoice-payers"
            value={form.payer}
            onChange={(e) => setForm({ ...form, payer: e.target.value })}
          />
          <datalist id="invoice-payers">
            {payers.map((p) => (
              <option key={p} value={p} />
            ))}
          </datalist>
        </Field>
        <Field label="Valor" className="w-32">
          <input
            className={input}
            inputMode="decimal"
            placeholder="0,00"
            value={form.amount}
            onChange={(e) => setForm({ ...form, amount: e.target.value })}
          />
        </Field>
        <Field label="Moeda">
          <select
            className={input}
            value={form.currency}
            onChange={(e) => setForm({ ...form, currency: e.target.value })}
          >
            {["BRL", "USD", "EUR", "GBP"].map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </Field>
        <Field label="Conta ou observação (opcional)" className="min-w-52">
          <input
            className={input}
            maxLength={100}
            placeholder="Ex.: Inter PJ"
            value={form.note}
            onChange={(e) => setForm({ ...form, note: e.target.value })}
          />
        </Field>
        <Button type="submit" disabled={!valid || busy}>
          Adicionar
        </Button>
      </form>
      <p className="mt-3 text-xs text-slate-500">
        Para pagamentos que caíram numa conta fora do hub. Entra só nas notas, sem contar como renda
        em Finanças.
      </p>
    </Card>
  );
}

/** Client details, filled in once and reused in every message to the accountant. */
export function PayerDetails({
  payers,
  busy,
  onSave,
}: {
  payers: InvoicePayer[];
  busy: boolean;
  onSave: (key: string, body: PayerInput, done: () => void) => void;
}) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <Card title="Dados de quem paga">
      <ul className="divide-y divide-slate-100">
        {payers.map((p) => (
          <li key={p.key} className="py-1">
            <button
              type="button"
              aria-expanded={open === p.key}
              className="flex w-full items-center gap-2 py-2 text-left text-sm hover:bg-slate-50"
              onClick={() => setOpen(open === p.key ? null : p.key)}
            >
              <Chevron open={open === p.key} />
              <span className="min-w-0 flex-1 font-medium">{p.name}</span>
              {p.missing.length === 0 ? (
                <Badge tone="green">completo</Badge>
              ) : (
                <Badge tone="amber">
                  {p.missing.length === 1 ? "falta 1 dado" : `faltam ${p.missing.length} dados`}
                </Badge>
              )}
            </button>
            {open === p.key && (
              <PayerForm
                payer={p}
                busy={busy}
                onSave={(body) => onSave(p.key, body, () => setOpen(null))}
              />
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

type TextField = Exclude<keyof PayerInput, "no_tax_id">;

const FIELDS: { key: TextField; label: string; wide?: boolean; hint?: string }[] = [
  { key: "legal_name", label: "Razão social", wide: true },
  { key: "country", label: "País", hint: "Estados Unidos" },
  { key: "email", label: "E-mail (opcional)" },
  { key: "street", label: "Logradouro", wide: true },
  { key: "number", label: "Número" },
  { key: "district", label: "Bairro ou complemento" },
  { key: "city", label: "Cidade" },
  { key: "state", label: "Estado" },
  { key: "postal_code", label: "Código postal (ZIP)" },
];

function PayerForm({
  payer,
  busy,
  onSave,
}: {
  payer: InvoicePayer;
  busy: boolean;
  onSave: (body: PayerInput) => void;
}) {
  const [form, setForm] = useState<PayerInput>({
    legal_name: payer.legal_name ?? payer.name,
    tax_id: payer.tax_id,
    no_tax_id: payer.no_tax_id,
    street: payer.street,
    number: payer.number,
    district: payer.district,
    city: payer.city,
    state: payer.state,
    postal_code: payer.postal_code,
    country: payer.country,
    email: payer.email,
    service: payer.service,
  });
  return (
    <form
      className="grid gap-3 pt-1 pb-3 pl-6 sm:grid-cols-2 lg:grid-cols-4"
      onSubmit={(e) => {
        e.preventDefault();
        onSave(form);
      }}
    >
      {FIELDS.map((f) => (
        <Field key={f.key} label={f.label} className={f.wide ? "sm:col-span-2" : ""}>
          <input
            className={input}
            placeholder={f.hint}
            value={form[f.key] ?? ""}
            onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
          />
        </Field>
      ))}
      <div className="sm:col-span-2">
        <Field label="Identificação fiscal (EIN, nos Estados Unidos)">
          <input
            className={`${input} disabled:bg-slate-100`}
            disabled={form.no_tax_id}
            value={form.no_tax_id ? "" : (form.tax_id ?? "")}
            onChange={(e) => setForm({ ...form, tax_id: e.target.value })}
          />
        </Field>
        <label className="mt-1.5 flex items-center gap-2 text-xs text-slate-600">
          <input
            type="checkbox"
            className="accent-teal-700"
            checked={form.no_tax_id}
            onChange={(e) =>
              setForm({
                ...form,
                no_tax_id: e.target.checked,
                tax_id: e.target.checked ? null : form.tax_id,
              })
            }
          />
          Não tenho esse número
        </label>
      </div>
      <Field label="Descrição do serviço na nota" className="sm:col-span-2 lg:col-span-4">
        <textarea
          rows={2}
          className={input}
          placeholder="Ex.: Desenvolvimento de software sob encomenda"
          value={form.service ?? ""}
          onChange={(e) => setForm({ ...form, service: e.target.value })}
        />
      </Field>
      <div>
        <Button type="submit" disabled={busy}>
          Salvar
        </Button>
      </div>
    </form>
  );
}
