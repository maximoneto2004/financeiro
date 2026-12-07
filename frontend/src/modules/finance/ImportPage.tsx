import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Button, Card, Empty } from "../../components/ui";
import { formatBRL, formatDate } from "../../lib/format";
import { api, type Account, type ColumnMapping, type ImportPreview, type ImportRow } from "./api";

const input = "rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm";

const statusBadge: Record<ImportRow["status"], { label: string; tone: string }> = {
  new: { label: "Nova", tone: "green" },
  duplicate: { label: "Já importada", tone: "slate" },
  possible_duplicate: { label: "Talvez repetida", tone: "amber" },
};

const mappingLabels: Record<keyof ColumnMapping, string> = {
  date: "Data",
  description: "Descrição",
  amount: "Valor",
  debit: "Débito",
  credit: "Crédito",
};

async function toBase64(file: File): Promise<string> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return btoa(binary);
}

export function ImportPage() {
  const queryClient = useQueryClient();
  const accounts = useQuery({ queryKey: ["accounts", "all"], queryFn: () => api.accounts() });
  const [accountId, setAccountId] = useState<number | null>(null);
  const [file, setFile] = useState<{ name: string; content: string } | null>(null);
  const [mapping, setMapping] = useState<Partial<ColumnMapping> | null>(null);
  const [includeMaybe, setIncludeMaybe] = useState(false);
  const [invert, setInvert] = useState(false);
  const [result, setResult] = useState<string | null>(null);

  const request = () =>
    accountId && file
      ? {
          account_id: accountId,
          filename: file.name,
          content_base64: file.content,
          mapping,
          invert_signs: invert,
        }
      : null;

  const preview = useMutation({
    mutationFn: api.importPreview,
    onSuccess: (data: ImportPreview) => setMapping(data.mapping),
  });
  const commit = useMutation({
    mutationFn: api.importCommit,
    onSuccess: (data) => {
      setResult(
        `${data.created} transações importadas` +
          (data.skipped ? `, ${data.skipped} ignoradas (repetidas).` : "."),
      );
      preview.reset();
      setFile(null);
      setMapping(null);
      void queryClient.invalidateQueries();
    },
  });

  const runPreview = (nextMapping: Partial<ColumnMapping> | null = mapping) => {
    const body = request();
    if (body) preview.mutate({ ...body, mapping: nextMapping });
  };

  return (
    <div className="space-y-6">
      <Card title="Importar extrato (OFX ou CSV)">
        <p className="mb-4 text-sm text-slate-500">
          Use para contas que o Open Finance não cobre (por exemplo, o Inter PJ) ou para trazer um
          histórico antigo. O arquivo é lido só no seu computador; nada é guardado além das
          transações. Importar o mesmo arquivo de novo não duplica nada.
        </p>
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-xs text-slate-500">
            Conta
            <select
              className={input}
              value={accountId ?? ""}
              onChange={(e) => {
                setAccountId(e.target.value ? Number(e.target.value) : null);
                preview.reset();
              }}
            >
              <option value="">Escolha a conta…</option>
              {accounts.data?.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.institution} · {a.name} ({a.owner_type})
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-xs text-slate-500">
            Arquivo
            <input
              type="file"
              accept=".ofx,.qfx,.csv,.txt"
              className="text-sm"
              onChange={async (e) => {
                const chosen = e.target.files?.[0];
                setResult(null);
                setMapping(null);
                preview.reset();
                setFile(chosen ? { name: chosen.name, content: await toBase64(chosen) } : null);
              }}
            />
          </label>
          <label className="flex items-center gap-2 pb-2 text-sm">
            <input
              type="checkbox"
              checked={invert}
              onChange={(e) => {
                setInvert(e.target.checked);
                preview.reset();
              }}
            />
            Inverter sinais (fatura que mostra compras como positivas)
          </label>
          <Button
            disabled={!accountId || !file || preview.isPending}
            onClick={() => runPreview(null)}
          >
            Ver prévia
          </Button>
        </div>
        {result && <p className="mt-3 text-sm text-emerald-700">{result}</p>}
        {(preview.error ?? commit.error) && (
          <p className="mt-3 text-sm text-rose-600">{(preview.error ?? commit.error)?.message}</p>
        )}
      </Card>

      {preview.data && (
        <PreviewCard
          data={preview.data}
          mapping={mapping ?? {}}
          onMapping={(next) => {
            setMapping(next);
            runPreview(next);
          }}
          includeMaybe={includeMaybe}
          onIncludeMaybe={setIncludeMaybe}
          saving={commit.isPending}
          onSave={() => {
            const body = request();
            if (body) commit.mutate({ ...body, include_possible_duplicates: includeMaybe });
          }}
        />
      )}

      <NewAccountCard
        onCreated={(account) => {
          setAccountId(account.id);
          void queryClient.invalidateQueries({ queryKey: ["accounts"] });
        }}
      />
    </div>
  );
}

function PreviewCard({
  data,
  mapping,
  onMapping,
  includeMaybe,
  onIncludeMaybe,
  saving,
  onSave,
}: {
  data: ImportPreview;
  mapping: Partial<ColumnMapping>;
  onMapping: (m: Partial<ColumnMapping>) => void;
  includeMaybe: boolean;
  onIncludeMaybe: (v: boolean) => void;
  saving: boolean;
  onSave: () => void;
}) {
  const toSave = data.new + (includeMaybe ? data.possible_duplicates : 0);
  return (
    <Card
      title={`Prévia (${data.format.toUpperCase()}): ${data.rows.length} linhas`}
      action={
        <Button disabled={toSave === 0 || saving} onClick={onSave}>
          Importar {toSave}
        </Button>
      }
    >
      {data.format === "csv" && (
        <div className="mb-4 flex flex-wrap gap-3">
          {(Object.keys(mappingLabels) as (keyof ColumnMapping)[]).map((key) => (
            <label key={key} className="flex flex-col gap-1 text-xs text-slate-500">
              Coluna de {mappingLabels[key]}
              <select
                className={input}
                value={mapping[key] ?? ""}
                onChange={(e) => onMapping({ ...mapping, [key]: e.target.value || null })}
              >
                <option value="">—</option>
                {data.columns.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </label>
          ))}
        </div>
      )}
      <p className="mb-3 text-sm text-slate-600">
        {data.new} novas · {data.duplicates} já importadas · {data.possible_duplicates} talvez
        repetidas (mesmo dia e valor de uma transação que já existe nesta conta)
      </p>
      {data.possible_duplicates > 0 && (
        <label className="mb-3 flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={includeMaybe}
            onChange={(e) => onIncludeMaybe(e.target.checked)}
          />
          Importar também as que talvez sejam repetidas
        </label>
      )}
      {data.rows.length === 0 ? (
        <Empty>Nenhuma linha reconhecida. Confira as colunas acima.</Empty>
      ) : (
        <div className="max-h-[28rem] overflow-auto">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-white text-left text-xs text-slate-500">
              <tr>
                <th className="py-2">Data</th>
                <th>Descrição</th>
                <th className="text-right">Valor</th>
                <th className="pl-3">Situação</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.rows.map((row) => (
                <tr key={row.external_id}>
                  <td className="py-1.5 whitespace-nowrap">{formatDate(row.date)}</td>
                  <td className="max-w-md truncate">{row.description}</td>
                  <td
                    className={`text-right tabular-nums ${row.amount_cents < 0 ? "" : "text-emerald-700"}`}
                  >
                    {formatBRL(row.amount_cents)}
                  </td>
                  <td className="pl-3">
                    <Badge tone={statusBadge[row.status].tone}>
                      {statusBadge[row.status].label}
                    </Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

function NewAccountCard({ onCreated }: { onCreated: (a: Account) => void }) {
  const [name, setName] = useState("");
  const [institution, setInstitution] = useState("");
  const [type, setType] = useState<Account["type"]>("checking");
  const [owner, setOwner] = useState<Account["owner_type"]>("PF");
  const create = useMutation({
    mutationFn: api.createAccount,
    onSuccess: (account) => {
      setName("");
      setInstitution("");
      onCreated(account);
    },
  });
  return (
    <Card title="Nova conta manual">
      <p className="mb-3 text-sm text-slate-500">
        Para uma conta que não vem pelo Open Finance. Depois, importe o extrato nela.
      </p>
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (name.trim() && institution.trim())
            create.mutate({ name, institution, type, owner_type: owner });
        }}
      >
        <input
          className={input}
          placeholder="Instituição (ex.: Banco Inter)"
          value={institution}
          onChange={(e) => setInstitution(e.target.value)}
        />
        <input
          className={input}
          placeholder="Nome (ex.: Conta PJ)"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <select
          className={input}
          value={type}
          onChange={(e) => setType(e.target.value as Account["type"])}
        >
          <option value="checking">Conta corrente</option>
          <option value="savings">Poupança</option>
          <option value="credit_card">Cartão de crédito</option>
        </select>
        <select
          className={input}
          value={owner}
          onChange={(e) => setOwner(e.target.value as Account["owner_type"])}
        >
          <option value="PF">PF</option>
          <option value="PJ">PJ</option>
        </select>
        <Button type="submit" disabled={create.isPending}>
          Criar conta
        </Button>
      </form>
    </Card>
  );
}
