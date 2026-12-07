import { get, request } from "../../lib/http";

export type DocStatus = "expired" | "expiring" | "ok" | "none";

export interface DocumentInput {
  name: string;
  kind: string;
  holder: string | null;
  number_hint: string | null;
  issued_on: string | null;
  expires_on: string | null;
  remind_days: number;
  location: string | null;
  notes: string | null;
  archived: boolean;
}

export interface Doc extends DocumentInput {
  id: number;
  demo: boolean;
  status: DocStatus;
  days_left: number | null;
  file_name: string | null;
}

export const documentsApi = {
  list: (archived = false) => get<Doc[]>("/api/documents", { archived }),
  kinds: () => get<string[]>("/api/documents/kinds"),
  create: (body: DocumentInput) => request<Doc>("POST", "/api/documents", { body }),
  update: (id: number, body: DocumentInput) =>
    request<Doc>("PUT", `/api/documents/${id}`, { body }),
  remove: (id: number) => request<void>("DELETE", `/api/documents/${id}`),
  upload: (id: number, file_name: string, content_base64: string) =>
    request<Doc>("PUT", `/api/documents/${id}/file`, { body: { file_name, content_base64 } }),
  removeFile: (id: number) => request<Doc>("DELETE", `/api/documents/${id}/file`),
  fileUrl: (id: number) => `/api/documents/${id}/file`,
};

export const STATUS: Record<DocStatus, { label: string; tone: string }> = {
  expired: { label: "Vencido", tone: "red" },
  expiring: { label: "Vence logo", tone: "amber" },
  ok: { label: "Em dia", tone: "green" },
  none: { label: "Sem validade", tone: "slate" },
};

/** "vence em 12 dias", "vence hoje", "venceu há 3 dias". */
export function expiryLabel(days: number | null): string {
  if (days === null) return "sem data de validade";
  if (days === 0) return "vence hoje";
  if (days < 0) return `venceu há ${-days} dia${days === -1 ? "" : "s"}`;
  if (days >= 365) {
    const years = Math.floor(days / 365);
    return `vence em ${years} ano${years > 1 ? "s" : ""}`;
  }
  if (days > 60) return `vence em ${Math.round(days / 30)} meses`;
  return `vence em ${days} dia${days === 1 ? "" : "s"}`;
}

/** Adds months to an ISO date (for "garantia de 12 meses"). */
export function addMonths(iso: string, months: number): string {
  const [y, m, d] = iso.split("-").map(Number);
  const target = new Date(Date.UTC(y, m - 1 + months, 1));
  const last = new Date(
    Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0),
  ).getUTCDate();
  target.setUTCDate(Math.min(d, last));
  return target.toISOString().slice(0, 10);
}

export function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1] ?? "");
    reader.onerror = () => reject(reader.error ?? new Error("Não consegui ler o arquivo"));
    reader.readAsDataURL(file);
  });
}
