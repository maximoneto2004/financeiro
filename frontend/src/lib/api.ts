export type Owner = "all" | "PF" | "PJ";

export interface Health {
  status: string;
  version: string;
  database: string;
  pluggy_configured: boolean;
  whatsapp_configured: boolean;
  demo_data: boolean;
}

export interface Account {
  id: number;
  institution: string;
  name: string;
  type: "checking" | "credit_card" | "savings";
  owner_type: "PF" | "PJ";
  source: "pluggy" | "inter_api" | "file" | "manual";
  active: boolean;
  balance_cents: number | null;
  balance_updated_at: string | null;
}

export interface Category {
  id: number;
  name: string;
  parent_id: number | null;
  color: string;
  icon: string | null;
  kind: "expense" | "income" | "transfer";
}

export interface Transaction {
  id: number;
  account_id: number;
  date: string;
  amount_cents: number;
  description: string;
  category_id: number | null;
  provider_category: string | null;
  source: Account["source"];
  is_internal_transfer: boolean;
  notes: string | null;
}

export interface MonthSummary {
  month: string;
  owner: Owner;
  income_cents: number;
  expense_cents: number;
  transaction_count: number;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

type Params = Record<string, string | number | boolean | null | undefined>;

export async function request<T>(
  method: string,
  path: string,
  options: { params?: Params; body?: unknown } = {},
): Promise<T> {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(options.params ?? {})) {
    if (value !== undefined && value !== null && value !== "") query.set(key, String(value));
  }
  const qs = query.toString();
  const response = await fetch(qs ? `${path}?${qs}` : path, {
    method,
    headers: options.body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });
  if (!response.ok) {
    let detail = `Erro ${response.status}`;
    try {
      const data = (await response.json()) as { detail?: unknown };
      if (typeof data.detail === "string") detail = data.detail;
    } catch {
      // keep the generic message
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

const get = <T>(path: string, params?: Params) => request<T>("GET", path, { params });

export interface SyncRun {
  id: number;
  started_at: string;
  finished_at: string | null;
  status: "running" | "success" | "partial" | "error" | "skipped";
  items_synced: number;
  new_transactions: number;
  error: string | null;
}

export interface PluggyItemState {
  item_id: string;
  connector_name: string | null;
  status: string | null;
  execution_status: string | null;
  error_code: string | null;
  consent_expires_at: string | null;
  last_updated_at: string | null;
  checked_at: string;
  expired: boolean;
  expires_soon: boolean;
}

export interface SyncStatus {
  configured: boolean;
  item_count: number;
  scheduler_enabled: boolean;
  sync_hour: number;
  next_run_at: string | null;
  last_success_at: string | null;
  running: boolean;
  runs: SyncRun[];
  items: PluggyItemState[];
}

export interface SyncResult {
  run_id: number;
  status: SyncRun["status"];
  message: string;
}

export const api = {
  health: () => get<Health>("/api/health"),
  accounts: (owner: Owner = "all") => get<Account[]>("/api/accounts", { owner }),
  updateAccount: (id: number, body: Partial<Pick<Account, "name" | "owner_type" | "active">>) =>
    request<Account>("PATCH", `/api/accounts/${id}`, { body }),
  categories: () => get<Category[]>("/api/categories"),
  transactions: (owner: Owner, limit = 15) =>
    get<Transaction[]>("/api/transactions", { owner, limit }),
  monthSummary: (owner: Owner) => get<MonthSummary>("/api/summary/month", { owner }),
  syncStatus: () => get<SyncStatus>("/api/sync/status"),
  syncNow: () => request<SyncResult>("POST", "/api/sync"),
};
