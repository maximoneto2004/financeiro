import { get, request } from "../../lib/http";

export type Owner = "all" | "PF" | "PJ";

export interface FinanceInfo {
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
  raw_description: string | null;
  category_id: number | null;
  category_source: "user" | "rule" | "provider" | "default";
  provider_category: string | null;
  source: Account["source"];
  status: "pending" | "posted";
  is_internal_transfer: boolean;
  internal_status: "auto" | "confirmed" | "rejected" | null;
  transfer_pair_id: number | null;
  notes: string | null;
}

export interface TransactionFilters {
  owner?: Owner;
  date_from?: string;
  date_to?: string;
  account_id?: number;
  category_id?: number;
  uncategorized?: boolean;
  search?: string;
  internal?: "include" | "exclude" | "only" | "review";
  direction?: "in" | "out";
  limit?: number;
  offset?: number;
}

export interface TransactionPage {
  items: Transaction[];
  total: number;
  income_cents: number;
  expense_cents: number;
}

export interface RuleSuggestion {
  pattern: string;
  category_id: number;
  matches: number;
}

export interface TransactionUpdate {
  category_id?: number;
  notes?: string | null;
  is_internal_transfer?: boolean;
}

export interface TransferPair {
  outflow: Transaction;
  inflow: Transaction;
}

export interface Rule {
  id: number;
  pattern: string;
  is_regex: boolean;
  field: "description" | "raw_description";
  category_id: number;
  priority: number;
  active: boolean;
}

export type RuleInput = Omit<Rule, "id">;

export interface MonthSummary {
  month: string;
  owner: Owner;
  income_cents: number;
  expense_cents: number;
  transaction_count: number;
}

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
  last_synced_at: string | null;
  last_error: string | null;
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
  info: () => get<FinanceInfo>("/api/finance/info"),
  accounts: (owner: Owner = "all") => get<Account[]>("/api/finance/accounts", { owner }),
  updateAccount: (id: number, body: Partial<Pick<Account, "name" | "owner_type" | "active">>) =>
    request<Account>("PATCH", `/api/finance/accounts/${id}`, { body }),
  categories: () => get<Category[]>("/api/finance/categories"),
  transactions: (filters: TransactionFilters) =>
    get<TransactionPage>("/api/finance/transactions", { ...filters }),
  updateTransaction: (id: number, body: TransactionUpdate) =>
    request<{ transaction: Transaction; rule_suggestion: RuleSuggestion | null }>(
      "PATCH",
      `/api/finance/transactions/${id}`,
      { body },
    ),
  bulkCategory: (ids: number[], category_id: number) =>
    request<{ updated: number }>("POST", "/api/finance/transactions/bulk-category", {
      body: { ids, category_id },
    }),
  transfersToReview: () => get<TransferPair[]>("/api/finance/transfers/review"),
  confirmAllTransfers: () =>
    request<{ confirmed: number }>("POST", "/api/finance/transfers/confirm-all"),
  detectTransfers: () => request<{ pairs: number }>("POST", "/api/finance/transfers/detect"),
  rules: () => get<Rule[]>("/api/finance/rules"),
  createRule: (body: Partial<RuleInput> & { pattern: string; category_id: number }) =>
    request<{ rule: Rule; applied: number }>("POST", "/api/finance/rules", { body }),
  updateRule: (id: number, body: RuleInput) =>
    request<Rule>("PUT", `/api/finance/rules/${id}`, { body }),
  deleteRule: (id: number) => request<void>("DELETE", `/api/finance/rules/${id}`),
  previewRule: (body: RuleInput) =>
    request<{ matches: number }>("POST", "/api/finance/rules/preview", { body }),
  recategorize: () => request<{ changed: number }>("POST", "/api/finance/rules/recategorize"),
  monthSummary: (owner: Owner) => get<MonthSummary>("/api/finance/summary/month", { owner }),
  syncStatus: () => get<SyncStatus>("/api/finance/sync/status"),
  syncNow: () => request<SyncResult>("POST", "/api/finance/sync"),
};
