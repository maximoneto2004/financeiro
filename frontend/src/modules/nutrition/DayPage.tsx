import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ProgressBar } from "../../components/Progress";
import { Donut } from "../../components/charts";
import { Button, Card, Collapsible, Empty } from "../../components/ui";
import { PALETTE } from "../../lib/chartTheme";
import { toISODate } from "../../lib/dates";
import { formatDate } from "../../lib/format";
import {
  MEALS,
  grams,
  nutritionApi,
  scaled,
  toEntryInput,
  type Entry,
  type Food,
  type InterpretedItem,
  type Meal,
  type Summary,
} from "./api";
import { FoodPicker } from "./FoodPicker";
import { Recorder } from "./Recorder";

function shift(day: string, days: number): string {
  const d = new Date(`${day}T12:00:00`);
  d.setDate(d.getDate() + days);
  return toISODate(d);
}

export function DayPage() {
  const today = toISODate(new Date());
  const [day, setDay] = useState(today);
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="ghost" onClick={() => setDay(shift(day, -1))} aria-label="Dia anterior">
          ‹
        </Button>
        <input
          type="date"
          className="rounded-lg border border-slate-200 px-2 py-1.5 text-sm"
          value={day}
          max={today}
          onChange={(e) => e.target.value && setDay(e.target.value)}
        />
        <Button
          variant="ghost"
          disabled={day >= today}
          onClick={() => setDay(shift(day, 1))}
          aria-label="Próximo dia"
        >
          ›
        </Button>
        {day !== today && (
          <Button variant="ghost" onClick={() => setDay(today)}>
            Hoje
          </Button>
        )}
      </div>
      <Totals day={day} />
      <Breakdown day={day} />
      <TellYourDay key={day} day={day} />
      <Diary day={day} />
    </div>
  );
}

function Breakdown({ day }: { day: string }) {
  const entries = useQuery({
    queryKey: ["nutrition-entries", day],
    queryFn: () => nutritionApi.entries(day),
  });
  const list = entries.data ?? [];
  if (!list.length) return null;
  const sum = (pick: (e: Entry) => number) => list.reduce((s, e) => s + pick(e), 0);
  // kcal from each macro (4 / 4 / 9 kcal per gram); values are in decigrams.
  const macros = [
    {
      key: "p",
      label: "Proteína",
      color: PALETTE[0],
      cents: Math.round((sum((e) => e.protein_dg) * 4) / 10),
    },
    {
      key: "c",
      label: "Carboidrato",
      color: PALETTE[1],
      cents: Math.round((sum((e) => e.carbs_dg) * 4) / 10),
    },
    {
      key: "g",
      label: "Gordura",
      color: PALETTE[2],
      cents: Math.round((sum((e) => e.fat_dg) * 9) / 10),
    },
  ];
  const meals = MEALS.map((m, i) => ({
    key: m.key,
    label: m.label,
    color: PALETTE[i],
    cents: list.filter((e) => e.meal === m.key).reduce((s, e) => s + e.kcal, 0),
  })).filter((m) => m.cents > 0);
  const kcal = (n: number) => `${n} kcal`;
  return (
    <Collapsible id="nutrition:breakdown" title="Como foi o dia" summary={kcal(sum((e) => e.kcal))}>
      <div className="grid gap-6 xl:grid-cols-2">
        <div>
          <p className="mb-3 text-sm font-medium text-slate-600">De onde vieram as calorias</p>
          <Donut slices={macros} centerLabel="dos macros" format={kcal} />
        </div>
        <div>
          <p className="mb-3 text-sm font-medium text-slate-600">Calorias por refeição</p>
          <Donut slices={meals} centerLabel="no dia" format={kcal} />
        </div>
      </div>
    </Collapsible>
  );
}

function Totals({ day }: { day: string }) {
  const summary = useQuery({
    queryKey: ["nutrition-summary", day],
    queryFn: () => nutritionApi.summary(day, 7),
  });
  const data: Summary | undefined = summary.data;
  if (!data) return null;
  const t = data.today;
  const rows: { label: string; value: number; goal: number | null; text: string }[] = [
    { label: "Calorias", value: t?.kcal ?? 0, goal: data.goals.kcal, text: `${t?.kcal ?? 0} kcal` },
    {
      label: "Proteína",
      value: (t?.protein_dg ?? 0) / 10,
      goal: data.goals.protein_g,
      text: grams(t?.protein_dg ?? 0),
    },
    {
      label: "Carboidrato",
      value: (t?.carbs_dg ?? 0) / 10,
      goal: data.goals.carbs_g,
      text: grams(t?.carbs_dg ?? 0),
    },
    {
      label: "Gordura",
      value: (t?.fat_dg ?? 0) / 10,
      goal: data.goals.fat_g,
      text: grams(t?.fat_dg ?? 0),
    },
  ];
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {rows.map((r) => {
        const share = r.goal ? Math.round((r.value * 100) / r.goal) : 0;
        return (
          <div key={r.label} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-sm text-slate-500">{r.label}</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums">{r.text}</p>
            {r.goal ? (
              <>
                <ProgressBar
                  share={share}
                  tone={share > 110 ? "rose" : share >= 90 ? "teal" : "sky"}
                  className="mt-3"
                />
                <p className="mt-1 text-xs text-slate-500">
                  meta {r.goal}
                  {r.label === "Calorias" ? " kcal" : " g"} · {share}%
                </p>
              </>
            ) : (
              <p className="mt-2 text-xs text-slate-400">sem meta (defina em Histórico e metas)</p>
            )}
          </div>
        );
      })}
    </div>
  );
}

interface Draft {
  said: string;
  meal: Meal;
  grams: number;
  food: Food | null;
  options: Food[];
  note: string;
}

function TellYourDay({ day }: { day: string }) {
  const queryClient = useQueryClient();
  const status = useQuery({ queryKey: ["nutrition-status"], queryFn: nutritionApi.status });
  const [text, setText] = useState("");
  const [items, setItems] = useState<Draft[] | null>(null);
  const transcribe = useMutation({
    mutationFn: ({ b64, mime }: { b64: string; mime: string }) =>
      nutritionApi.transcribe(b64, mime),
    onSuccess: (r) => setText((t) => (t ? `${t} ${r.text}` : r.text)),
  });
  const interpret = useMutation({
    mutationFn: () => nutritionApi.interpret(text),
    onSuccess: (found: InterpretedItem[]) =>
      setItems(
        found.map((i) => ({
          said: i.said,
          meal: i.meal,
          grams: i.grams,
          food: i.food,
          options: [...(i.food ? [i.food] : []), ...i.alternatives],
          note:
            i.grams_source === "measure"
              ? `${i.quantity} ${i.unit}`
              : i.grams_source === "estimate"
                ? `${i.quantity} ${i.unit} (estimado)`
                : "porção não entendida",
        })),
      ),
  });
  const save = useMutation({
    mutationFn: () =>
      nutritionApi.addEntries(
        (items ?? [])
          .filter((i) => i.food)
          .map((i) => toEntryInput(i.food!, i.meal, i.grams, day, i.said)),
      ),
    onSuccess: () => {
      setItems(null);
      setText("");
      void queryClient.invalidateQueries({ queryKey: ["nutrition-entries"] });
      void queryClient.invalidateQueries({ queryKey: ["nutrition-summary"] });
    },
  });
  const update = (index: number, patch: Partial<Draft>) =>
    setItems((list) => list && list.map((it, i) => (i === index ? { ...it, ...patch } : it)));

  const s = status.data;
  return (
    <Card title="Contar o que comi">
      <p className="text-sm text-slate-600">
        Grave um áudio ou escreva, do jeito que falaria: “no café comi dois pães franceses com
        manteiga e um café com leite; no almoço, 4 colheres de arroz, uma concha de feijão e um
        bife”. Depois confira e ajuste antes de salvar.
      </p>
      {s && (
        <p className="mt-1 text-xs text-slate-500">
          Transcrição:{" "}
          {s.transcriber === null
            ? "indisponível (veja o README: Whisper local)"
            : s.transcriber_local
              ? "Whisper no seu computador"
              : "OpenAI (chave no .env)"}
          {" · "}Interpretação:{" "}
          {s.ai_provider === null
            ? "IA desligada"
            : `${s.ai_local ? "Ollama local" : s.ai_provider} (${s.ai_model})`}
          . O áudio não é guardado.
        </p>
      )}
      <div className="mt-3">
        <Recorder
          disabled={transcribe.isPending || s?.transcriber === null}
          onDone={(b64, mime) => transcribe.mutate({ b64, mime })}
        />
        {transcribe.isPending && <p className="mt-2 text-sm text-slate-500">Transcrevendo…</p>}
        {transcribe.error && (
          <p className="mt-2 text-sm text-rose-600">{transcribe.error.message}</p>
        )}
      </div>
      <textarea
        aria-label="O que você comeu"
        className="mt-3 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
        rows={3}
        placeholder="Ou escreva aqui o que comeu…"
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <div className="mt-2 flex gap-2">
        <Button disabled={!text.trim() || interpret.isPending} onClick={() => interpret.mutate()}>
          {interpret.isPending ? "Interpretando…" : "Interpretar"}
        </Button>
      </div>
      {interpret.error && <p className="mt-2 text-sm text-rose-600">{interpret.error.message}</p>}

      {items && (
        <div className="mt-4">
          {items.length === 0 ? (
            <Empty>Não encontrei alimentos no texto.</Empty>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-slate-500">
                  <th className="pb-1 font-normal">Você disse</th>
                  <th className="pb-1 font-normal">Alimento (TACO)</th>
                  <th className="pb-1 font-normal">Gramas</th>
                  <th className="pb-1 font-normal">Refeição</th>
                  <th className="pb-1 text-right font-normal">kcal</th>
                  <th />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((it, i) => (
                  <tr key={i}>
                    <td className="py-1.5 pr-2">
                      <p>{it.said}</p>
                      <p className="text-xs text-slate-500">{it.note}</p>
                    </td>
                    <td className="w-72 py-1.5 pr-2">
                      <FoodPicker
                        value={it.food}
                        initial={it.options}
                        onChange={(food) => update(i, { food })}
                      />
                    </td>
                    <td className="py-1.5 pr-2">
                      <input
                        aria-label={`Gramas de ${it.said}`}
                        inputMode="numeric"
                        className="w-20 rounded-lg border border-slate-200 px-2 py-1.5"
                        value={it.grams}
                        onChange={(e) => update(i, { grams: Number(e.target.value) || 0 })}
                      />
                    </td>
                    <td className="py-1.5 pr-2">
                      <MealSelect value={it.meal} onChange={(meal) => update(i, { meal })} />
                    </td>
                    <td className="py-1.5 text-right tabular-nums">
                      {it.food ? scaled(it.food, it.grams).kcal : "-"}
                    </td>
                    <td className="py-1.5 pl-2 text-right">
                      <button
                        aria-label={`Tirar ${it.said}`}
                        className="text-slate-400 hover:text-rose-600"
                        onClick={() => setItems(items.filter((_, j) => j !== i))}
                      >
                        ×
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <div className="mt-3 flex items-center gap-2">
            <Button
              disabled={save.isPending || !items.some((i) => i.food)}
              onClick={() => save.mutate()}
            >
              Salvar {items.filter((i) => i.food).length} itens em {formatDate(day)}
            </Button>
            <Button variant="ghost" onClick={() => setItems(null)}>
              Descartar
            </Button>
          </div>
        </div>
      )}
    </Card>
  );
}

function MealSelect({ value, onChange }: { value: Meal; onChange: (m: Meal) => void }) {
  return (
    <select
      aria-label="Refeição"
      className="rounded-lg border border-slate-200 px-2 py-1.5"
      value={value}
      onChange={(e) => onChange(e.target.value as Meal)}
    >
      {MEALS.map((m) => (
        <option key={m.key} value={m.key}>
          {m.label}
        </option>
      ))}
    </select>
  );
}

function Diary({ day }: { day: string }) {
  const queryClient = useQueryClient();
  const entries = useQuery({
    queryKey: ["nutrition-entries", day],
    queryFn: () => nutritionApi.entries(day),
  });
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["nutrition-entries"] });
    void queryClient.invalidateQueries({ queryKey: ["nutrition-summary"] });
  };
  const remove = useMutation({ mutationFn: nutritionApi.deleteEntry, onSuccess: refresh });
  const [food, setFood] = useState<Food | null>(null);
  const [g, setG] = useState("100");
  const [meal, setMeal] = useState<Meal>("lunch");
  const add = useMutation({
    mutationFn: () => nutritionApi.addEntries([toEntryInput(food!, meal, Number(g), day, null)]),
    onSuccess: () => {
      setFood(null);
      refresh();
    },
  });
  const list = entries.data ?? [];

  return (
    <Card title={`Diário de ${formatDate(day)}`}>
      {list.length === 0 && <Empty>Nada registrado neste dia.</Empty>}
      {MEALS.map((m) => {
        const items = list.filter((e) => e.meal === m.key);
        if (!items.length) return null;
        const kcal = items.reduce((sum, e) => sum + e.kcal, 0);
        return (
          <div key={m.key} className="mb-4">
            <p className="flex justify-between text-sm font-medium">
              <span>{m.label}</span>
              <span className="tabular-nums text-slate-500">{kcal} kcal</span>
            </p>
            <ul className="divide-y divide-slate-100 text-sm">
              {items.map((e) => (
                <li key={e.id} className="flex items-center justify-between gap-3 py-1.5">
                  <span className="min-w-0 truncate">
                    {e.name} <span className="text-slate-500">· {e.grams} g</span>
                  </span>
                  <span className="flex shrink-0 items-center gap-3 tabular-nums text-slate-600">
                    {e.kcal} kcal · P {grams(e.protein_dg)} · C {grams(e.carbs_dg)} · G{" "}
                    {grams(e.fat_dg)}
                    <button
                      aria-label={`Apagar ${e.name}`}
                      className="text-slate-400 hover:text-rose-600"
                      onClick={() => remove.mutate(e.id)}
                    >
                      ×
                    </button>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
      <div className="mt-2 flex flex-wrap items-end gap-2 border-t border-slate-100 pt-3 text-sm">
        <div className="w-72">
          <p className="mb-1 text-xs text-slate-500">Adicionar à mão</p>
          <FoodPicker value={food} onChange={setFood} />
        </div>
        <input
          aria-label="Gramas"
          inputMode="numeric"
          className="w-20 rounded-lg border border-slate-200 px-2 py-1.5"
          value={g}
          onChange={(e) => setG(e.target.value)}
        />
        <span className="pb-2 text-slate-500">g</span>
        <MealSelect value={meal} onChange={setMeal} />
        <Button disabled={!food || !(Number(g) > 0) || add.isPending} onClick={() => add.mutate()}>
          Adicionar
        </Button>
        {food?.measures.length ? (
          <span className="pb-2 text-xs text-slate-500">
            {food.measures
              .slice(0, 3)
              .map(([name, grams]) => `${name}: ${grams} g`)
              .join(" · ")}
          </span>
        ) : null}
      </div>
    </Card>
  );
}
