import { useQuery } from "@tanstack/react-query";
import { DemoNote } from "../../components/DemoNote";
import { Badge, Empty } from "../../components/ui";
import { STATUS, documentsApi, expiryLabel } from "./api";

export function DocumentsToday() {
  const docs = useQuery({ queryKey: ["documents", false], queryFn: () => documentsApi.list() });
  if (!docs.data) return <Empty>Carregando…</Empty>;
  const urgent = docs.data.filter((d) => d.status === "expired" || d.status === "expiring");
  const demo = docs.data.some((d) => d.demo) && <DemoNote />;
  if (!urgent.length) {
    const next = docs.data.find((d) => d.days_left !== null);
    return (
      <>
        {demo}
        <Empty>
          Tudo em dia.
          {next && ` Próximo: ${next.name}, ${expiryLabel(next.days_left)}.`}
        </Empty>
      </>
    );
  }
  return (
    <>
      {demo}
      <ul className="divide-y divide-slate-100 text-sm">
        {urgent.map((d) => (
          <li key={d.id} className="flex items-center justify-between gap-3 py-2">
            <span>
              {d.name}
              <span className="block text-xs text-slate-500">{expiryLabel(d.days_left)}</span>
            </span>
            <Badge tone={STATUS[d.status].tone}>{STATUS[d.status].label}</Badge>
          </li>
        ))}
      </ul>
    </>
  );
}
