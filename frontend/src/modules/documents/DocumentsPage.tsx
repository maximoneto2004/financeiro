import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Button, Card, Empty } from "../../components/ui";
import { formatDate } from "../../lib/format";
import {
  STATUS,
  addMonths,
  documentsApi,
  expiryLabel,
  fileToBase64,
  type Doc,
  type DocumentInput,
} from "./api";

const EMPTY: DocumentInput = {
  name: "",
  kind: "Documento",
  holder: null,
  number_hint: null,
  issued_on: null,
  expires_on: null,
  remind_days: 30,
  location: null,
  notes: null,
  archived: false,
};

export function DocumentsPage() {
  const [archived, setArchived] = useState(false);
  const docs = useQuery({
    queryKey: ["documents", archived],
    queryFn: () => documentsApi.list(archived),
  });
  const [editing, setEditing] = useState<Doc | "new" | null>(null);
  const list = docs.data ?? [];
  const urgent = list.filter((d) => d.status === "expired" || d.status === "expiring").length;
  return (
    <div className="space-y-6">
      {list.some((d) => d.demo) && (
        <p className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Estes documentos são de demonstração. Cadastre o primeiro e eles somem.
        </p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-600">
          {archived
            ? "Arquivados"
            : urgent
              ? `${urgent} precisa${urgent > 1 ? "m" : ""} de atenção`
              : "Tudo em dia"}
        </p>
        <div className="flex gap-2">
          <Button variant="ghost" onClick={() => setArchived(!archived)}>
            {archived ? "Ver ativos" : "Ver arquivados"}
          </Button>
          <Button onClick={() => setEditing("new")}>Novo documento</Button>
        </div>
      </div>
      {editing && (
        <DocumentForm
          key={editing === "new" ? "new" : editing.id}
          doc={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
        />
      )}
      <Card>
        {docs.isLoading ? (
          <Empty>Carregando…</Empty>
        ) : list.length === 0 ? (
          <Empty>
            {archived
              ? "Nada arquivado."
              : "Cadastre CNH, passaporte, garantias e seguros para ser avisado antes de vencer."}
          </Empty>
        ) : (
          <ul className="divide-y divide-slate-100">
            {list.map((d) => (
              <DocumentRow key={d.id} doc={d} onEdit={() => setEditing(d)} />
            ))}
          </ul>
        )}
      </Card>
      <p className="text-xs text-slate-500">
        Os dados e anexos ficam só no seu computador (pasta data/documents). Evite guardar números
        completos de documentos: um final já ajuda a identificar.
      </p>
    </div>
  );
}

function DocumentRow({ doc, onEdit }: { doc: Doc; onEdit: () => void }) {
  const s = STATUS[doc.status];
  return (
    <li className="flex flex-wrap items-center gap-3 py-3">
      <div className="min-w-48 flex-1">
        <p className="font-medium">
          {doc.name}
          {doc.holder && <span className="ml-2 text-xs text-slate-500">de {doc.holder}</span>}
        </p>
        <p className="text-xs text-slate-500">
          {[doc.kind, doc.number_hint, doc.location].filter(Boolean).join(" · ")}
        </p>
      </div>
      {doc.file_name && (
        <a
          className="text-xs text-teal-700 hover:underline"
          href={documentsApi.fileUrl(doc.id)}
          target="_blank"
          rel="noreferrer"
        >
          📎 {doc.file_name}
        </a>
      )}
      <div className="w-44 text-right text-sm">
        <p className="tabular-nums">{doc.expires_on ? formatDate(doc.expires_on) : "—"}</p>
        <p className="text-xs text-slate-500">{expiryLabel(doc.days_left)}</p>
      </div>
      <div className="w-28 text-right">
        <Badge tone={s.tone}>{s.label}</Badge>
      </div>
      <button type="button" className="text-xs text-teal-700 hover:underline" onClick={onEdit}>
        Editar
      </button>
    </li>
  );
}

function DocumentForm({ doc, onClose }: { doc: Doc | null; onClose: () => void }) {
  const qc = useQueryClient();
  const kinds = useQuery({ queryKey: ["documents", "kinds"], queryFn: documentsApi.kinds });
  const [form, setForm] = useState<DocumentInput>(doc ? { ...doc } : EMPTY);
  const [months, setMonths] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const done = () => {
    void qc.invalidateQueries({ queryKey: ["documents"] });
    onClose();
  };
  const save = useMutation({
    mutationFn: async () => {
      const saved = doc ? await documentsApi.update(doc.id, form) : await documentsApi.create(form);
      if (file) await documentsApi.upload(saved.id, file.name, await fileToBase64(file));
      return saved;
    },
    onSuccess: done,
  });
  const remove = useMutation({ mutationFn: () => documentsApi.remove(doc!.id), onSuccess: done });
  const removeFile = useMutation({
    mutationFn: () => documentsApi.removeFile(doc!.id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["documents"] }),
  });
  const input = "mt-1 w-full rounded-lg border border-slate-300 px-3 py-2";
  const set = <K extends keyof DocumentInput>(key: K, value: DocumentInput[K]) =>
    setForm({ ...form, [key]: value });
  const applyMonths = (value: string) => {
    setMonths(value);
    const n = Number(value);
    if (form.issued_on && n > 0) set("expires_on", addMonths(form.issued_on, n));
  };
  return (
    <Card title={doc ? `Editar: ${doc.name}` : "Novo documento"}>
      <form
        className="grid gap-4 sm:grid-cols-3"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <label className="text-sm sm:col-span-2">
          <span className="text-slate-600">Nome</span>
          <input
            required
            className={input}
            value={form.name}
            onChange={(e) => set("name", e.target.value)}
            placeholder="Ex.: CNH, Passaporte, Garantia da geladeira"
          />
        </label>
        <label className="text-sm">
          <span className="text-slate-600">Tipo</span>
          <input
            list="document-kinds"
            className={input}
            value={form.kind}
            onChange={(e) => set("kind", e.target.value)}
          />
          <datalist id="document-kinds">
            {(kinds.data ?? []).map((k) => (
              <option key={k} value={k} />
            ))}
          </datalist>
        </label>
        <label className="text-sm">
          <span className="text-slate-600">Emitido / comprado em</span>
          <input
            type="date"
            className={input}
            value={form.issued_on ?? ""}
            onChange={(e) => set("issued_on", e.target.value || null)}
          />
        </label>
        <label className="text-sm">
          <span className="text-slate-600">Vence em</span>
          <input
            type="date"
            className={input}
            value={form.expires_on ?? ""}
            onChange={(e) => set("expires_on", e.target.value || null)}
          />
        </label>
        <label className="text-sm">
          <span className="text-slate-600">ou validade em meses</span>
          <input
            type="number"
            min={1}
            className={input}
            value={months}
            disabled={!form.issued_on}
            placeholder={form.issued_on ? "Ex.: 12" : "Preencha a data ao lado"}
            onChange={(e) => applyMonths(e.target.value)}
          />
        </label>
        <label className="text-sm">
          <span className="text-slate-600">Avisar quantos dias antes</span>
          <input
            type="number"
            min={0}
            max={365}
            className={input}
            value={form.remind_days}
            onChange={(e) => set("remind_days", Number(e.target.value) || 0)}
          />
        </label>
        <label className="text-sm">
          <span className="text-slate-600">Identificação (opcional)</span>
          <input
            className={input}
            value={form.number_hint ?? ""}
            placeholder="Ex.: final 1234"
            onChange={(e) => set("number_hint", e.target.value || null)}
          />
        </label>
        <label className="text-sm">
          <span className="text-slate-600">De quem (opcional)</span>
          <input
            className={input}
            value={form.holder ?? ""}
            placeholder="Se não for seu"
            onChange={(e) => set("holder", e.target.value || null)}
          />
        </label>
        <label className="text-sm sm:col-span-2">
          <span className="text-slate-600">Onde está guardado</span>
          <input
            className={input}
            value={form.location ?? ""}
            onChange={(e) => set("location", e.target.value || null)}
          />
        </label>
        <label className="text-sm">
          <span className="text-slate-600">Anexo (PDF ou foto)</span>
          <input
            type="file"
            accept=".pdf,.png,.jpg,.jpeg,.webp,.heic"
            className="mt-1 block w-full text-sm"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
          {doc?.file_name && !file && (
            <span className="mt-1 block text-xs text-slate-500">
              Atual: {doc.file_name}{" "}
              <button
                type="button"
                className="text-rose-600 hover:underline"
                onClick={() => removeFile.mutate()}
              >
                remover
              </button>
            </span>
          )}
        </label>
        <label className="text-sm sm:col-span-3">
          <span className="text-slate-600">Notas</span>
          <input
            className={input}
            value={form.notes ?? ""}
            onChange={(e) => set("notes", e.target.value || null)}
          />
        </label>
        <div className="flex flex-wrap gap-2 sm:col-span-3">
          <Button type="submit" disabled={save.isPending}>
            Salvar
          </Button>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          {doc && (
            <>
              <Button
                variant="ghost"
                className="ml-auto"
                onClick={() => {
                  set("archived", !form.archived);
                }}
              >
                {form.archived ? "Desarquivar ao salvar" : "Arquivar ao salvar"}
              </Button>
              <Button
                variant="danger"
                onClick={() => {
                  if (window.confirm(`Apagar "${doc.name}"?`)) remove.mutate();
                }}
              >
                Apagar
              </Button>
            </>
          )}
        </div>
        {save.isError && <p className="text-sm text-rose-700">{save.error.message}</p>}
      </form>
    </Card>
  );
}
