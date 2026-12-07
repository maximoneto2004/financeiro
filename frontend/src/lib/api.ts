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

async function get<T>(path: string, params: Record<string, string | number> = {}): Promise<T> {
  const query = new URLSearchParams(
    Object.entries(params).map(([key, value]) => [key, String(value)]),
  ).toString();
  const response = await fetch(query ? `${path}?${query}` : path);
  if (!response.ok) {
    throw new Error(`Erro ${response.status} ao chamar ${path}`);
  }
  return (await response.json()) as T;
}

export const api = {
  health: () => get<Health>("/api/health"),
  accounts: (owner: Owner) => get<Account[]>("/api/accounts", { owner }),
  categories: () => get<Category[]>("/api/categories"),
  transactions: (owner: Owner, limit = 15) =>
    get<Transaction[]>("/api/transactions", { owner, limit }),
  monthSummary: (owner: Owner) => get<MonthSummary>("/api/summary/month", { owner }),
};
