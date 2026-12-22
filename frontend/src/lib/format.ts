const brl = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });

/** Formats integer cents as Brazilian reais, e.g. 123456 -> "R$ 1.234,56". */
export function formatBRL(cents: number): string {
  return brl.format(cents / 100);
}

/** Formats integer cents in any ISO currency, e.g. (1500, "USD") -> "US$ 15,00". */
export function formatMoney(cents: number, currency = "BRL"): string {
  if (currency === "BRL") return formatBRL(cents);
  try {
    return new Intl.NumberFormat("pt-BR", { style: "currency", currency }).format(cents / 100);
  } catch {
    return `${currency} ${(cents / 100).toFixed(2)}`;
  }
}

/** Formats an ISO date ("2026-12-07" or full timestamp) as "07/12/2026" without timezone shifts. */
export function formatDate(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!match) return iso;
  const [, year, month, day] = match;
  return `${day}/${month}/${year}`;
}

const monthNames = [
  "janeiro",
  "fevereiro",
  "março",
  "abril",
  "maio",
  "junho",
  "julho",
  "agosto",
  "setembro",
  "outubro",
  "novembro",
  "dezembro",
];

/** "2026-12" -> "dezembro de 2026". */
export function formatMonth(month: string): string {
  const [year, mon] = month.split("-").map(Number);
  const name = monthNames[mon - 1];
  return name ? `${name} de ${year}` : month;
}

const dateTime = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "America/Fortaleza",
});

/** Formats a timestamp in Fortaleza time, e.g. "07/12/2026, 09:30". */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const value = new Date(iso);
  return Number.isNaN(value.getTime()) ? iso : dateTime.format(value);
}

const compact = new Intl.NumberFormat("pt-BR", {
  notation: "compact",
  maximumFractionDigits: 1,
});

/** Short axis labels: 123456 cents -> "1,2 mil". */
export function formatCompactBRL(cents: number): string {
  return compact.format(cents / 100);
}

/** Percentage change, e.g. +12% / -3%. Null when there is no base. */
export function percentChange(current: number, previous: number): number | null {
  if (!previous) return null;
  return Math.round(((current - previous) / previous) * 100);
}

const shortMonths = [
  "jan",
  "fev",
  "mar",
  "abr",
  "mai",
  "jun",
  "jul",
  "ago",
  "set",
  "out",
  "nov",
  "dez",
];

/** "2026-12" -> "dez/26". */
export function formatShortMonth(month: string): string {
  const [year, mon] = month.split("-").map(Number);
  return `${shortMonths[mon - 1]}/${String(year).slice(2)}`;
}
