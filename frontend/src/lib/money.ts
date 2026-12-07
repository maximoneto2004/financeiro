/** Parses what people type as money ("1.234,56", "1234.5", "R$ 20 mil") into integer cents. */
export function parseMoney(input: string): number | null {
  let text = input
    .trim()
    .toLowerCase()
    .replace(/r\$|\s/g, "");
  let multiplier = 1;
  if (text.endsWith("mil")) {
    multiplier = 1000;
    text = text.slice(0, -3);
  }
  if (!text) return null;
  if (text.includes(",")) {
    text = text.replace(/\./g, "").replace(",", ".");
  } else if (/^\d{1,3}(\.\d{3})+$/.test(text)) {
    text = text.replace(/\./g, "");
  }
  const value = Number(text);
  if (!Number.isFinite(value)) return null;
  return Math.round(value * multiplier * 100);
}

/** Cents to an editable string: 123456 -> "1234,56". */
export function centsToInput(cents: number | null | undefined): string {
  if (cents === null || cents === undefined) return "";
  return (cents / 100).toFixed(2).replace(".", ",");
}
