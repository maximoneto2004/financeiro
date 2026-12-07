import { useQuery } from "@tanstack/react-query";
import { ProgressBar } from "../../components/Progress";
import { DemoNote } from "../../components/DemoNote";
import { Badge, Empty } from "../../components/ui";
import { PACE, goalsApi } from "./api";

export function GoalsToday() {
  const goals = useQuery({ queryKey: ["life-goals"], queryFn: goalsApi.list });
  const active = (goals.data ?? []).filter((g) => g.status === "active");
  if (!goals.data) return <Empty>Carregando…</Empty>;
  if (!active.length)
    return (
      <Empty>
        <a className="text-teal-700 hover:underline" href="#/metas-de-vida">
          Defina uma meta
        </a>{" "}
        para acompanhar aqui.
      </Empty>
    );
  // the ones that need attention first
  const rank = { late: 0, behind: 1, on_track: 2, ahead: 3, none: 4, done: 5 };
  const top = [...active].sort((a, b) => rank[a.pace] - rank[b.pace]).slice(0, 4);
  return (
    <>
      {active.some((g) => g.demo) && <DemoNote />}
      <ul className="space-y-3 text-sm">
        {top.map((g) => (
          <li key={g.id}>
            <div className="flex items-center justify-between gap-2">
              <span className="truncate">{g.title}</span>
              <span className="flex items-center gap-2">
                {PACE[g.pace].label && <Badge tone={PACE[g.pace].tone}>{PACE[g.pace].label}</Badge>}
                <span className="w-10 text-right tabular-nums text-slate-500">
                  {Math.round(g.share * 100)}%
                </span>
              </span>
            </div>
            <ProgressBar share={g.share * 100} className="mt-1" />
          </li>
        ))}
      </ul>
    </>
  );
}
