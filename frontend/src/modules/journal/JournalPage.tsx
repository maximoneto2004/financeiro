import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Donut } from "../../components/charts";
import { Badge, Button, Card, Collapsible, Empty, StatCard } from "../../components/ui";
import { BLUE_RAMP } from "../../lib/chartTheme";
import { toISODate } from "../../lib/dates";
import { formatDate } from "../../lib/format";
import { MOODS, journalApi, parseTags, type DayView, type Entry } from "./api";

const GRID = "#e2e8f0";
const AXIS = "#64748b";
// sequential, one hue: worse moods lighter
const MOOD_COLORS = ["#c7dcf7", "#9cc1f0", "#6ea3e8", "#257de0", "#1b5fae"];
const WEEKDAYS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"];

function shift(iso: string, days: number): string {
  const d = new Date(`${iso}T12:00:00`);
  d.setDate(d.getDate() + days);
  return toISODate(d);
}

export function JournalPage() {
  const today = toISODate(new Date());
  const [day, setDay] = useState(today);
  const view = useQuery({ queryKey: ["journal", "day", day], queryFn: () => journalApi.day(day) });
  return (
    <div className="grid gap-6 xl:grid-cols-[3fr_2fr]">
      <div className="space-y-6">
        <Card
          title={
            <span className="flex items-center gap-2">
              <button
                type="button"
                aria-label="Dia anterior"
                className="rounded px-2 text-slate-500 hover:bg-slate-100"
                onClick={() => setDay(shift(day, -1))}
              >
                ‹
              </button>
              {day === today ? "Hoje" : formatDate(day)}
              <button
                type="button"
                aria-label="Próximo dia"
                className="rounded px-2 text-slate-500 hover:bg-slate-100 disabled:opacity-30"
                disabled={day >= today}
                onClick={() => setDay(shift(day, 1))}
              >
                ›
              </button>
            </span>
          }
          action={
            day !== today ? (
              <Button variant="ghost" onClick={() => setDay(today)}>
                Voltar para hoje
              </Button>
            ) : undefined
          }
        >
          {view.data ? <EntryEditor key={day} view={view.data} /> : <Empty>Carregando…</Empty>}
        </Card>
        {view.data && view.data.on_this_day.length > 0 && (
          <Collapsible id="journal:on-this-day" title="Neste dia">
            <ul className="space-y-3">
              {view.data.on_this_day.map(([label, e]) => (
                <li key={e.day} className="text-sm">
                  <p className="text-xs font-semibold text-slate-500">
                    {label} · {formatDate(e.day)} {e.mood ? MOODS[e.mood - 1].emoji : ""}
                  </p>
                  <p className="line-clamp-3 whitespace-pre-line text-slate-700">{e.text}</p>
                </li>
              ))}
            </ul>
          </Collapsible>
        )}
        <Recent onOpen={setDay} />
      </div>
      <Stats />
    </div>
  );
}

function EntryEditor({ view }: { view: DayView }) {
  const qc = useQueryClient();
  const e = view.entry;
  const [mood, setMood] = useState<number | null>(e?.mood ?? null);
  const [energy, setEnergy] = useState<number | null>(e?.energy ?? null);
  const [text, setText] = useState(e?.text ?? "");
  const [tags, setTags] = useState(e?.tags.join(", ") ?? "");
  const save = useMutation({
    mutationFn: () => journalApi.save(view.day, { mood, energy, text, tags: parseTags(tags) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["journal"] }),
  });
  const remove = useMutation({
    mutationFn: () => journalApi.remove(view.day),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["journal"] }),
  });
  const dirty =
    mood !== (e?.mood ?? null) ||
    energy !== (e?.energy ?? null) ||
    text !== (e?.text ?? "") ||
    parseTags(tags).join() !== (e?.tags ?? []).join();
  return (
    <form
      className="space-y-4"
      onSubmit={(ev) => {
        ev.preventDefault();
        save.mutate();
      }}
    >
      <div>
        <p className="text-sm text-slate-600">Como você está?</p>
        <div className="mt-1 flex gap-2">
          {MOODS.map((m) => (
            <button
              key={m.value}
              type="button"
              title={m.label}
              aria-label={m.label}
              aria-pressed={mood === m.value}
              onClick={() => setMood(mood === m.value ? null : m.value)}
              className={`h-11 w-11 rounded-xl text-2xl transition ${
                mood === m.value ? "bg-teal-100 ring-2 ring-teal-600" : "hover:bg-slate-100"
              } ${mood !== null && mood !== m.value ? "opacity-40" : ""}`}
            >
              {m.emoji}
            </button>
          ))}
        </div>
      </div>
      <div>
        <p className="text-sm text-slate-600">Energia</p>
        <div className="mt-1 flex gap-1">
          {[1, 2, 3, 4, 5].map((n) => (
            <button
              key={n}
              type="button"
              aria-label={`Energia ${n} de 5`}
              aria-pressed={energy === n}
              onClick={() => setEnergy(energy === n ? null : n)}
              className={`h-3 w-10 rounded-full ${energy !== null && n <= energy ? "bg-amber-500" : "bg-slate-200 hover:bg-slate-300"}`}
            />
          ))}
        </div>
      </div>
      <label className="block text-sm">
        <span className="text-slate-500 italic">{view.prompt}</span>
        <textarea
          rows={8}
          className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-[15px] leading-relaxed"
          value={text}
          onChange={(ev) => setText(ev.target.value)}
          placeholder="Escreva livre. Fica só no seu computador."
        />
      </label>
      <label className="block text-sm">
        <span className="text-slate-600">Tags</span>
        <input
          className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
          value={tags}
          onChange={(ev) => setTags(ev.target.value)}
          placeholder="trabalho, família, treino…"
        />
      </label>
      <div className="flex items-center gap-2">
        <Button type="submit" disabled={!dirty || save.isPending}>
          {e ? "Salvar" : "Guardar"}
        </Button>
        {save.isSuccess && !dirty && <span className="text-sm text-emerald-700">Salvo ✓</span>}
        {e && (
          <Button
            variant="ghost"
            className="ml-auto"
            onClick={() => {
              if (window.confirm("Apagar a entrada deste dia?")) remove.mutate();
            }}
          >
            Apagar
          </Button>
        )}
      </div>
      {save.isError && <p className="text-sm text-rose-700">{save.error.message}</p>}
    </form>
  );
}

function Recent({ onOpen }: { onOpen: (day: string) => void }) {
  const [q, setQ] = useState("");
  const entries = useQuery({
    queryKey: ["journal", "entries", q],
    queryFn: () => journalApi.entries({ q: q || undefined, limit: 30 }),
  });
  const list: Entry[] = entries.data ?? [];
  return (
    <Card
      title="Entradas"
      action={
        <input
          className="w-48 rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
          placeholder="Buscar…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
      }
    >
      {list.length === 0 ? (
        <Empty>{q ? "Nada encontrado." : "Nenhuma entrada ainda."}</Empty>
      ) : (
        <ul className="divide-y divide-slate-100">
          {list.map((e) => (
            <li key={e.day}>
              <button
                type="button"
                className="flex w-full items-start gap-3 py-2.5 text-left hover:bg-slate-50"
                onClick={() => {
                  onOpen(e.day);
                  window.scrollTo({ top: 0, behavior: "smooth" });
                }}
              >
                <span className="w-6 text-lg">{e.mood ? MOODS[e.mood - 1].emoji : "·"}</span>
                <span className="w-20 shrink-0 text-sm text-slate-500 tabular-nums">
                  {formatDate(e.day)}
                </span>
                <span className="line-clamp-2 flex-1 text-sm text-slate-700">
                  {e.text || <em className="text-slate-400">sem texto</em>}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function Stats() {
  const stats = useQuery({ queryKey: ["journal", "stats"], queryFn: () => journalApi.stats(30) });
  const s = stats.data;
  if (!s) return null;
  const points = s.days.map(([day, mood]) => ({ day: formatDate(day).slice(0, 5), mood }));
  const fmt = (n: number | null) => (n === null ? "—" : n.toFixed(1).replace(".", ","));
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4">
        <StatCard
          label="Sequência"
          value={`${s.streak} dia${s.streak === 1 ? "" : "s"}`}
          hint={`${s.total_entries} entradas no total`}
        />
        <StatCard
          label="Humor médio (30 dias)"
          value={
            s.average_mood
              ? `${MOODS[Math.round(s.average_mood) - 1].emoji} ${fmt(s.average_mood)}`
              : "—"
          }
          hint={`energia ${fmt(s.average_energy)}`}
        />
      </div>
      <Collapsible id="journal:mood" title="Humor nos últimos 30 dias">
        {s.entries === 0 ? (
          <Empty>Escreva alguns dias para ver o gráfico.</Empty>
        ) : (
          <div className="h-44" role="img" aria-label="Humor por dia nos últimos 30 dias">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={points} margin={{ top: 8, right: 4, bottom: 0, left: 0 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis
                  dataKey="day"
                  tick={{ fill: AXIS, fontSize: 11 }}
                  tickLine={false}
                  axisLine={{ stroke: GRID }}
                  interval={6}
                />
                <YAxis
                  domain={[0, 5]}
                  ticks={[1, 3, 5]}
                  tick={{ fill: AXIS, fontSize: 11 }}
                  tickLine={false}
                  axisLine={false}
                  width={20}
                />
                <Tooltip
                  formatter={(v) => {
                    const m = MOODS[Number(v) - 1];
                    return [m ? `${m.emoji} ${m.label}` : "—", "Humor"];
                  }}
                />
                <Bar dataKey="mood" radius={[4, 4, 0, 0]} maxBarSize={14} isAnimationActive={false}>
                  {points.map((p, i) => (
                    <Cell key={i} fill={p.mood ? MOOD_COLORS[p.mood - 1] : "transparent"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Collapsible>
      {s.entries > 0 && (
        <Collapsible
          id="journal:mood-split"
          title="Como foram os dias"
          summary={`${s.entries} dias`}
        >
          <Donut
            slices={MOODS.map((m) => ({
              key: String(m.value),
              label: `${m.emoji} ${m.label}`,
              color: BLUE_RAMP[m.value + 1],
              cents: s.days.filter(([, mood]) => mood === m.value).length,
            })).filter((x) => x.cents > 0)}
            centerLabel="dias com humor"
            format={(n) => `${n} dia${n === 1 ? "" : "s"}`}
          />
        </Collapsible>
      )}
      {s.mood_by_weekday.some((v) => v !== null) && (
        <Collapsible id="journal:weekday" title="Humor por dia da semana">
          <ul className="space-y-1.5 text-sm">
            {s.mood_by_weekday.map((v, i) => (
              <li key={i} className="flex items-center gap-3">
                <span className="w-8 text-slate-500">{WEEKDAYS[i]}</span>
                <div className="h-2 flex-1 rounded-full bg-slate-100">
                  <div
                    className="h-2 rounded-full bg-[#257de0]"
                    style={{ width: `${((v ?? 0) / 5) * 100}%` }}
                  />
                </div>
                <span className="w-8 text-right tabular-nums text-slate-600">{fmt(v)}</span>
              </li>
            ))}
          </ul>
        </Collapsible>
      )}
      {s.top_tags.length > 0 && (
        <Collapsible
          id="journal:tags"
          summary={`${s.top_tags.length}`}
          title="Assuntos mais frequentes"
        >
          <div className="flex flex-wrap gap-2">
            {s.top_tags.map(([tag, n]) => (
              <Badge key={tag} tone="blue">
                #{tag} · {n}
              </Badge>
            ))}
          </div>
        </Collapsible>
      )}
    </div>
  );
}
