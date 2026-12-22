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
  source: "pluggy" | "inter_api" | "wise_api" | "file" | "manual";
  active: boolean;
  balance_cents: number | null;
  balance_updated_at: string | null;
  /** ISO code; balance_cents is always BRL, balance_original_cents is in this currency. */
  currency: string;
  balance_original_cents: number | null;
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
  /** Always BRL. */
  amount_cents: number;
  /** Currency the transaction was made in; original_amount_cents is in it when not BRL. */
  currency: string;
  original_amount_cents: number | null;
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
  installment_number: number | null;
  installment_total: number | null;
  provider_date: string | null;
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
  /** One side is null when the bank flagged a transfer whose other account is not synced. */
  outflow: Transaction | null;
  inflow: Transaction | null;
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

export interface MonthTotals {
  month: string;
  income_cents: number;
  expense_cents: number;
}

export interface CategoryTotal {
  category_id: number;
  name: string;
  color: string;
  amount_cents: number;
  previous_cents: number;
}

export interface DaySummary {
  date: string;
  expense_cents: number;
  income_cents: number;
  count: number;
  categories: CategoryTotal[];
  items: { description: string; amount_cents: number; category: string }[];
}

export interface ExpectedIncome {
  id: number;
  name: string;
  currency: "BRL" | "USD";
  amount_cents: number;
  day_of_month: number;
  owner_type: "PF" | "PJ";
  expected_date: string;
  expected_brl_cents: number | null;
  received: {
    transaction_id: number;
    date: string;
    amount_cents: number;
    effective_rate: string | null;
  } | null;
}

export interface Forecast {
  is_current_month: boolean;
  days_elapsed: number;
  days_in_month: number;
  income_so_far_cents: number;
  expense_so_far_cents: number;
  projected_income_cents: number;
  projected_expense_cents: number;
  pending_income_cents: number;
  daily_expense_rate_cents: number;
  projected_balance_cents: number;
  points: { date: string; actual_cents: number | null; projected_cents: number | null }[];
}

export interface Dashboard {
  month: string;
  owner: Owner;
  current: MonthTotals;
  previous: MonthTotals;
  by_category: CategoryTotal[];
  evolution: MonthTotals[];
  by_owner: { owner: "PF" | "PJ"; income_cents: number; expense_cents: number }[];
  top_expenses: Transaction[];
  delivery: {
    spent_cents: number;
    orders: number;
    previous_cents: number;
    limit_cents: number | null;
    category_id: number | null;
  };
  forecast: Forecast;
  incomes: ExpectedIncome[];
  fx: { rate: string; quoted_on: string; stale: boolean } | null;
}

export interface Slice {
  key: string;
  label: string;
  color: string;
  cents: number;
  count: number;
  previous_cents: number;
  children: Slice[];
}

export interface DayTotal {
  day: string;
  expense_cents: number;
  income_cents: number;
  count: number;
}

export interface WeekdayTotal {
  weekday: number;
  label: string;
  average_cents: number;
  share: number;
}

export interface Merchant {
  key: string;
  name: string;
  cents: number;
  count: number;
  previous_cents: number;
  new: boolean;
  person: boolean;
}

export interface TrendSeries {
  key: string;
  name: string;
  color: string;
  values: number[];
}

export interface AccountTotal {
  label: string;
  income_cents: number;
  expense_cents: number;
}

export interface Insight {
  tone: "good" | "bad" | "neutral";
  text: string;
}

export interface Analysis {
  month: string;
  income_cents: number;
  expense_cents: number;
  previous_income_cents: number;
  previous_expense_cents: number;
  savings_rate: number | null;
  through: string | null;
  scheduled_income_cents: number;
  scheduled_expense_cents: number;
  own_names_configured: boolean;
  income_sources: Slice[];
  payers: Slice[];
  expenses: Slice[];
  accounts: AccountTotal[];
  days: DayTotal[];
  weekdays: WeekdayTotal[];
  merchants: Merchant[];
  trend_months: string[];
  trend: TrendSeries[];
  insights: Insight[];
}

export interface RecurringIncome {
  id: number;
  name: string;
  currency: "BRL" | "USD";
  amount_cents: number;
  day_of_month: number;
  owner_type: "PF" | "PJ";
  match_text: string | null;
  active: boolean;
}

export type RecurringIncomeInput = Omit<RecurringIncome, "id">;

export interface BudgetLine {
  category_id: number;
  category_name: string;
  color: string;
  parent_name: string | null;
  limit_cents: number;
  spent_cents: number;
  share: number;
  status: "ok" | "warning" | "over";
  inherited_from: string | null;
}

export interface MonthlyGoalStatus {
  month: string;
  max_spend_cents: number | null;
  save_target_cents: number | null;
  spent_cents: number;
  income_cents: number;
  saved_cents: number;
  spend_share: number | null;
  save_share: number | null;
}

export interface NetWorthLevel {
  id: number;
  name: string;
  target_cents: number;
  share: number;
  achieved_at: string | null;
}

export interface FundStatus {
  id: number;
  name: string;
  color: string;
  icon: string | null;
  target_cents: number | null;
  balance_cents: number;
  share: number | null;
}

export interface GoalsOverview {
  monthly: MonthlyGoalStatus;
  net_worth: {
    value_cents: number;
    accounts_cents: number;
    assets_cents: number;
    level: number;
    next_goal: NetWorthLevel | null;
    goals: NetWorthLevel[];
    history: [string, number][];
  };
  funds: FundStatus[];
}

export interface Asset {
  id: number;
  name: string;
  value_cents: number;
}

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
  run_id: number | null;
  status: SyncRun["status"];
  message: string;
}

export interface ImportRow {
  date: string;
  amount_cents: number;
  description: string;
  external_id: string;
  status: "new" | "duplicate" | "possible_duplicate";
}

export type ColumnMapping = Record<
  "date" | "description" | "amount" | "debit" | "credit",
  string | null
>;

export interface ImportPreview {
  format: "ofx" | "csv";
  columns: string[];
  mapping: Partial<ColumnMapping>;
  rows: ImportRow[];
  new: number;
  duplicates: number;
  possible_duplicates: number;
}

export interface ImportRequest {
  account_id: number;
  filename: string;
  content_base64: string;
  mapping?: Partial<ColumnMapping> | null;
  invert_signs?: boolean;
}

export interface RecurringCharge {
  key: string;
  name: string;
  category: string | null;
  cadence: "weekly" | "monthly" | "yearly";
  cadence_label: string;
  average_cents: number;
  monthly_cents: number;
  last_date: string;
  next_date: string;
  occurrences: number;
  active: boolean;
  is_ai: boolean;
  ignored: boolean;
}

export interface AiTool {
  key: string;
  name: string;
  monthly_cents: number;
  last_date: string;
  charges: number;
  months: { month: string; cents: number }[];
}

export interface RecurringOverview {
  charges: RecurringCharge[];
  ai_tools: AiTool[];
  monthly_cents: number;
  annual_cents: number;
  ai_monthly_cents: number;
  ai_annual_cents: number;
}

export interface AiStatus {
  provider: "ollama" | "anthropic" | "openai" | null;
  model: string | null;
  local: boolean;
  available: boolean;
}

export interface AiSuggestion {
  transaction_id: number;
  description: string;
  amount_cents: number;
  category_id: number;
  category_path: string;
  confidence: number;
}

export interface AiSuggestions {
  provider: string;
  model: string;
  local: boolean;
  suggestions: AiSuggestion[];
  skipped: number;
}

export interface WiseStatus {
  configured: boolean;
  last_at: string | null;
  last_new: number | null;
  last_accounts: number | null;
  last_error: string | null;
}

export interface InterStatus {
  configured: boolean;
  last_at: string | null;
  last_new: number | null;
  last_error: string | null;
}

export interface InvoiceReceipt {
  /** "tx-<id>" (Wise) or "manual-<id>" (added by hand). */
  id: string;
  date: string;
  payer: string;
  payer_key: string;
  /** BRL (PTAX of the day when received in another currency). */
  amount_cents: number;
  currency: string;
  original_amount_cents: number | null;
  manual: boolean;
  /** Only on receipts added by hand, e.g. the account the money went to. */
  note: string | null;
  /** Needs no invoice. */
  skipped: boolean;
  sent: boolean;
}

/** Money received in a week (Monday to Sunday) that needs an invoice. */
export interface InvoiceWeek {
  start: string;
  end: string;
  receipts: InvoiceReceipt[];
  total_cents: number;
  issued: boolean;
  sent_at: string | null;
  /** Receipts that arrived after the week was sent to the accountant. */
  late_count: number;
}

export interface PayerInput {
  legal_name: string | null;
  tax_id: string | null;
  /** The client has no tax id to give. */
  no_tax_id: boolean;
  street: string | null;
  number: string | null;
  district: string | null;
  city: string | null;
  state: string | null;
  postal_code: string | null;
  country: string | null;
  email: string | null;
  service: string | null;
}

/** Who pays, i.e. who the invoice is issued to. */
export interface InvoicePayer extends PayerInput {
  key: string;
  name: string;
  /** Labels of what the invoice needs and is still blank. */
  missing: string[];
}

export interface Invoices {
  tracking_start: string;
  weeks: InvoiceWeek[];
  payers: InvoicePayer[];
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
  dashboard: (owner: Owner, month?: string) =>
    get<Dashboard>("/api/finance/dashboard", { owner, month }),
  day: (owner: Owner, day?: string) => get<DaySummary>("/api/finance/day", { owner, day }),
  analysis: (owner: Owner, month?: string) =>
    get<Analysis>("/api/finance/analysis", { owner, month }),
  recurringIncomes: () => get<RecurringIncome[]>("/api/finance/recurring-incomes"),
  createRecurringIncome: (body: RecurringIncomeInput) =>
    request<RecurringIncome>("POST", "/api/finance/recurring-incomes", { body }),
  updateRecurringIncome: (id: number, body: RecurringIncomeInput) =>
    request<RecurringIncome>("PUT", `/api/finance/recurring-incomes/${id}`, { body }),
  deleteRecurringIncome: (id: number) =>
    request<void>("DELETE", `/api/finance/recurring-incomes/${id}`),
  budgets: (owner: Owner, month?: string) =>
    get<BudgetLine[]>("/api/finance/budgets", { owner, month }),
  setBudget: (category_id: number, limit_cents: number, month?: string) =>
    request<BudgetLine[]>("PUT", "/api/finance/budgets", {
      body: { category_id, limit_cents, month },
    }),
  goals: (owner: Owner) => get<GoalsOverview>("/api/finance/goals", { owner }),
  setMonthlyGoal: (body: { max_spend_cents: number | null; save_target_cents: number | null }) =>
    request<MonthlyGoalStatus>("PUT", "/api/finance/goals/monthly", { body }),
  createNetWorthGoal: (body: { name: string; target_cents: number }) =>
    request<NetWorthLevel>("POST", "/api/finance/goals/net-worth", { body }),
  updateNetWorthGoal: (id: number, body: { name: string; target_cents: number }) =>
    request<NetWorthLevel>("PUT", `/api/finance/goals/net-worth/${id}`, { body }),
  deleteNetWorthGoal: (id: number) => request<void>("DELETE", `/api/finance/goals/net-worth/${id}`),
  createFund: (body: { name: string; target_cents: number | null }) =>
    request<FundStatus>("POST", "/api/finance/funds", { body }),
  deleteFund: (id: number) => request<void>("DELETE", `/api/finance/funds/${id}`),
  addFundMovement: (id: number, amount_cents: number, note?: string) =>
    request<FundStatus>("POST", `/api/finance/funds/${id}/movements`, {
      body: { amount_cents, note },
    }),
  assets: () => get<Asset[]>("/api/finance/assets"),
  createAsset: (body: { name: string; value_cents: number }) =>
    request<Asset>("POST", "/api/finance/assets", { body }),
  updateAsset: (id: number, body: { name: string; value_cents: number }) =>
    request<Asset>("PUT", `/api/finance/assets/${id}`, { body }),
  deleteAsset: (id: number) => request<void>("DELETE", `/api/finance/assets/${id}`),
  syncStatus: () => get<SyncStatus>("/api/finance/sync/status"),
  syncNow: () => request<SyncResult>("POST", "/api/finance/sync"),
  createAccount: (body: {
    name: string;
    institution: string;
    type: Account["type"];
    owner_type: Account["owner_type"];
  }) => request<Account>("POST", "/api/finance/accounts", { body }),
  importPreview: (body: ImportRequest) =>
    request<ImportPreview>("POST", "/api/finance/import/preview", { body }),
  importCommit: (body: ImportRequest & { include_possible_duplicates: boolean }) =>
    request<{ created: number; skipped: number }>("POST", "/api/finance/import/commit", { body }),
  recurring: (owner: Owner) => get<RecurringOverview>("/api/finance/recurring", { owner }),
  updateRecurring: (key: string, body: { name?: string; ignored?: boolean }) =>
    request<void>("PATCH", `/api/finance/recurring/${encodeURIComponent(key)}`, { body }),
  aiStatus: () => get<AiStatus>("/api/ai/status"),
  aiSuggest: (limit = 80) =>
    request<AiSuggestions>("POST", "/api/finance/ai/suggest-categories", { body: { limit } }),
  aiAccept: (items: { transaction_id: number; category_id: number }[]) =>
    request<{ updated: number }>("POST", "/api/finance/ai/accept", { body: { items } }),
  interStatus: () => get<InterStatus>("/api/finance/sync/inter"),
  interSync: () => request<InterStatus>("POST", "/api/finance/sync/inter"),
  wiseStatus: () => get<WiseStatus>("/api/finance/sync/wise"),
  wiseSync: () => request<WiseStatus>("POST", "/api/finance/sync/wise"),
  invoices: () => get<Invoices>("/api/finance/invoices"),
  updateInvoiceWeek: (start: string, body: { issued?: boolean; sent?: boolean }) =>
    request<Invoices>("PUT", `/api/finance/invoices/weeks/${start}`, { body }),
  skipInvoiceReceipt: (id: string, skipped: boolean) =>
    request<Invoices>("PUT", `/api/finance/invoices/receipts/${id}`, { body: { skipped } }),
  addInvoiceReceipt: (body: {
    date: string;
    payer: string;
    amount_cents: number;
    currency: string;
    note: string | null;
  }) => request<Invoices>("POST", "/api/finance/invoices/receipts", { body }),
  deleteInvoiceReceipt: (id: string) =>
    request<Invoices>("DELETE", `/api/finance/invoices/receipts/${id}`),
  updateInvoicePayer: (key: string, body: PayerInput) =>
    request<Invoices>("PUT", `/api/finance/invoices/payers/${encodeURIComponent(key)}`, { body }),
  setInvoicesStart: (start: string) =>
    request<Invoices>("PUT", "/api/finance/invoices/start", { body: { start } }),
};
