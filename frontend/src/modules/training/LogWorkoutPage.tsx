import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Card, Empty } from "../../components/ui";
import { toISODate } from "../../lib/dates";
import {
  formatKg,
  parseKg,
  trainingApi,
  type Exercise,
  type PersonalRecord,
  type Workout,
} from "./api";

interface SetRow {
  weight: string;
  reps: string;
  rpe: string;
  warmup: boolean;
}

interface Block {
  exerciseId: number;
  sets: SetRow[];
}

interface Draft {
  date: string;
  title: string;
  duration: string;
  notes: string;
  blocks: Block[];
}

const today = () => toISODate(new Date());

const emptySet = (): SetRow => ({ weight: "", reps: "", rpe: "", warmup: false });

function kgText(grams: number): string {
  return grams ? String(grams / 1000).replace(".", ",") : "";
}

/** Turns a saved workout into an editable draft (optionally as a template for today). */
function toDraft(w: Workout, asTemplate: boolean): Draft {
  const blocks: Block[] = [];
  for (const s of w.sets) {
    let block = blocks[blocks.length - 1];
    if (!block || block.exerciseId !== s.exercise_id) {
      block = { exerciseId: s.exercise_id, sets: [] };
      blocks.push(block);
    }
    block.sets.push({
      weight: kgText(s.weight_g),
      reps: String(s.reps),
      rpe: s.rpe_x10 && !asTemplate ? String(s.rpe_x10 / 10).replace(".", ",") : "",
      warmup: s.warmup,
    });
  }
  return {
    date: asTemplate ? today() : w.date,
    title: w.title,
    duration: asTemplate || !w.duration_min ? "" : String(w.duration_min),
    notes: asTemplate ? "" : (w.notes ?? ""),
    blocks,
  };
}

function editId(): number | undefined {
  const query = window.location.hash.split("?")[1];
  const id = new URLSearchParams(query).get("id");
  return id ? Number(id) : undefined;
}

export function LogWorkoutPage() {
  const [id] = useState(editId);
  const existing = useQuery({
    queryKey: ["training-workout", id],
    queryFn: () => trainingApi.workout(id!),
    enabled: id !== undefined,
  });
  if (id === undefined) return <WorkoutEditor />;
  if (!existing.data)
    return <Empty>{existing.isError ? "Treino não encontrado." : "Carregando…"}</Empty>;
  return <WorkoutEditor id={id} initial={toDraft(existing.data, false)} />;
}

function WorkoutEditor({ id, initial }: { id?: number; initial?: Draft }) {
  const queryClient = useQueryClient();
  const exercises = useQuery({ queryKey: ["training-exercises"], queryFn: trainingApi.exercises });
  const overview = useQuery({ queryKey: ["training"], queryFn: trainingApi.overview });
  const [draft, setDraft] = useState<Draft>(
    initial ?? { date: today(), title: "", duration: "", notes: "", blocks: [] },
  );
  const [records, setRecords] = useState<PersonalRecord[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const repeat = useMutation({
    mutationFn: (title: string) => trainingApi.lastByTitle(title),
    onSuccess: (w) => w && setDraft(toDraft(w, true)),
  });
  const save = useMutation({
    mutationFn: () =>
      trainingApi.saveWorkout(
        {
          date: draft.date,
          title: draft.title.trim() || "Treino",
          notes: draft.notes.trim() || null,
          duration_min: draft.duration ? Number(draft.duration) : null,
          sets: draft.blocks.flatMap((b) =>
            b.sets
              .filter((s) => s.reps.trim() !== "")
              .map((s) => ({
                exercise_id: b.exerciseId,
                reps: Number(s.reps) || 0,
                weight_g: parseKg(s.weight),
                rpe_x10: s.rpe ? Math.round(Number(s.rpe.replace(",", ".")) * 10) || null : null,
                warmup: s.warmup,
              })),
          ),
        },
        id,
      ),
    onSuccess: (saved) => {
      setRecords(saved.new_records);
      void queryClient.invalidateQueries({ queryKey: ["training"] });
      void queryClient.invalidateQueries({ queryKey: ["training-exercises"] });
    },
    onError: (e) => setError(e.message),
  });

  const byId = new Map((exercises.data ?? []).map((e) => [e.id, e]));
  const update = (fn: (d: Draft) => void) =>
    setDraft((d) => {
      const next = structuredClone(d);
      fn(next);
      return next;
    });

  if (records)
    return (
      <Card title="Treino salvo">
        {records.length > 0 ? (
          <>
            <p className="text-lg font-semibold text-amber-700">
              🏆 {records.length === 1 ? "Novo recorde!" : `${records.length} novos recordes!`}
            </p>
            <ul className="mt-2 space-y-1 text-sm">
              {records.map((r) => (
                <li key={`${r.kind}-${r.exercise_id}`}>
                  {r.exercise}: {r.label.toLowerCase()} <strong>{r.detail}</strong>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="text-sm text-slate-600">Tudo registrado. Bom treino!</p>
        )}
        <div className="mt-4 flex gap-2">
          <a
            className="rounded-lg bg-teal-700 px-3.5 py-2 text-sm font-medium text-white"
            href="#/treino"
          >
            Ver painel
          </a>
        </div>
      </Card>
    );

  return (
    <div className="space-y-4">
      <Card title={id ? "Editar treino" : "Novo treino"}>
        <div className="grid gap-3 text-sm sm:grid-cols-4">
          <label className="flex flex-col gap-1">
            <span className="text-xs text-slate-500">Data</span>
            <input
              type="date"
              className="rounded-lg border border-slate-200 px-2 py-1.5"
              value={draft.date}
              onChange={(e) => update((d) => void (d.date = e.target.value))}
            />
          </label>
          <label className="flex flex-col gap-1 sm:col-span-2">
            <span className="text-xs text-slate-500">Nome do treino</span>
            <input
              list="training-titles"
              placeholder="Ex.: Treino A, Pernas, Empurrar"
              className="rounded-lg border border-slate-200 px-2 py-1.5"
              value={draft.title}
              onChange={(e) => update((d) => void (d.title = e.target.value))}
            />
            <datalist id="training-titles">
              {overview.data?.titles.map((t) => (
                <option key={t} value={t} />
              ))}
            </datalist>
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-xs text-slate-500">Duração (min)</span>
            <input
              inputMode="numeric"
              className="rounded-lg border border-slate-200 px-2 py-1.5"
              value={draft.duration}
              onChange={(e) => update((d) => void (d.duration = e.target.value))}
            />
          </label>
        </div>
        {!id && !!overview.data?.titles.length && (
          <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
            <span className="text-slate-500">Repetir o último:</span>
            {overview.data.titles.slice(0, 6).map((t) => (
              <button
                key={t}
                className="rounded-full border border-slate-200 px-3 py-1 hover:bg-slate-50"
                onClick={() => repeat.mutate(t)}
              >
                {t}
              </button>
            ))}
          </div>
        )}
      </Card>

      {draft.blocks.map((block, bi) => (
        <ExerciseBlock
          key={`${block.exerciseId}-${bi}`}
          block={block}
          exercise={byId.get(block.exerciseId)}
          onChange={(fn) => update((d) => fn(d.blocks[bi]))}
          onRemove={() => update((d) => void d.blocks.splice(bi, 1))}
        />
      ))}

      <Card>
        <AddExercise
          exercises={exercises.data ?? []}
          onAdd={(exerciseId) =>
            update((d) => void d.blocks.push({ exerciseId, sets: [emptySet(), emptySet()] }))
          }
        />
      </Card>

      <Card>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-xs text-slate-500">Notas</span>
          <textarea
            className="rounded-lg border border-slate-200 px-2 py-1.5"
            rows={2}
            value={draft.notes}
            onChange={(e) => update((d) => void (d.notes = e.target.value))}
          />
        </label>
        {error && <p className="mt-2 text-sm text-rose-600">{error}</p>}
        <div className="mt-3 flex gap-2">
          <Button
            disabled={save.isPending || draft.blocks.length === 0}
            onClick={() => {
              setError(null);
              save.mutate();
            }}
          >
            {save.isPending ? "Salvando…" : "Salvar treino"}
          </Button>
          <a className="rounded-lg px-3.5 py-2 text-sm text-slate-600" href="#/treino">
            Cancelar
          </a>
        </div>
      </Card>
    </div>
  );
}

function ExerciseBlock({
  block,
  exercise,
  onChange,
  onRemove,
}: {
  block: Block;
  exercise: Exercise | undefined;
  onChange: (fn: (b: Block) => void) => void;
  onRemove: () => void;
}) {
  const input = "w-24 rounded-lg border border-slate-200 px-2 py-1.5 tabular-nums";
  return (
    <Card
      title={exercise?.name ?? "Exercício"}
      action={
        <button className="text-sm text-slate-400 hover:text-rose-600" onClick={onRemove}>
          remover
        </button>
      }
    >
      <table className="text-sm">
        <thead>
          <tr className="text-left text-xs text-slate-500">
            <th className="w-12 pb-1 font-normal">Série</th>
            <th className="pb-1 font-normal">{exercise?.bodyweight ? "Carga extra (kg)" : "Kg"}</th>
            <th className="pb-1 font-normal">Reps</th>
            <th className="pb-1 font-normal">RPE</th>
            <th className="pb-1 font-normal">Aquec.</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {block.sets.map((s, si) => (
            <tr key={si}>
              <td className="py-1 text-slate-500">{si + 1}</td>
              <td className="py-1 pr-2">
                <input
                  aria-label={`Carga da série ${si + 1}`}
                  inputMode="decimal"
                  className={input}
                  value={s.weight}
                  onChange={(e) => onChange((b) => void (b.sets[si].weight = e.target.value))}
                />
              </td>
              <td className="py-1 pr-2">
                <input
                  aria-label={`Repetições da série ${si + 1}`}
                  inputMode="numeric"
                  className={input}
                  value={s.reps}
                  onChange={(e) => onChange((b) => void (b.sets[si].reps = e.target.value))}
                />
              </td>
              <td className="py-1 pr-2">
                <input
                  aria-label={`RPE da série ${si + 1}`}
                  inputMode="decimal"
                  placeholder="opcional"
                  className={input}
                  value={s.rpe}
                  onChange={(e) => onChange((b) => void (b.sets[si].rpe = e.target.value))}
                />
              </td>
              <td className="py-1 text-center">
                <input
                  type="checkbox"
                  aria-label={`Série ${si + 1} de aquecimento`}
                  checked={s.warmup}
                  onChange={(e) => onChange((b) => void (b.sets[si].warmup = e.target.checked))}
                />
              </td>
              <td className="py-1 text-right">
                <button
                  aria-label={`Remover série ${si + 1}`}
                  className="text-slate-400 hover:text-rose-600"
                  onClick={() => onChange((b) => void b.sets.splice(si, 1))}
                >
                  ×
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <button
        className="mt-2 text-sm text-teal-700"
        onClick={() =>
          onChange((b) => {
            const last = b.sets[b.sets.length - 1];
            b.sets.push(last ? { ...last, warmup: false } : emptySet());
          })
        }
      >
        + série
      </button>
      {exercise && exercise.workouts > 0 && <LastTime exerciseId={exercise.id} />}
    </Card>
  );
}

function LastTime({ exerciseId }: { exerciseId: number }) {
  const progress = useQuery({
    queryKey: ["training-progress", exerciseId],
    queryFn: () => trainingApi.progress(exerciseId),
  });
  const last = progress.data?.points.at(-1);
  if (!last) return null;
  return (
    <p className="mt-2 text-xs text-slate-500">
      Última vez: {formatKg(last.top_weight_g)} x {last.top_reps} · recorde{" "}
      {formatKg(progress.data!.best_weight_g)}
    </p>
  );
}

function AddExercise({ exercises, onAdd }: { exercises: Exercise[]; onAdd: (id: number) => void }) {
  const [value, setValue] = useState("");
  const groups = [...new Set(exercises.filter((e) => e.active).map((e) => e.muscle_group))];
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <select
        aria-label="Exercício para adicionar"
        className="rounded-lg border border-slate-200 px-2 py-1.5"
        value={value}
        onChange={(e) => setValue(e.target.value)}
      >
        <option value="">Adicionar exercício…</option>
        {groups.map((g) => (
          <optgroup key={g} label={g}>
            {exercises
              .filter((e) => e.active && e.muscle_group === g)
              .map((e) => (
                <option key={e.id} value={e.id}>
                  {e.name}
                </option>
              ))}
          </optgroup>
        ))}
      </select>
      <Button
        variant="ghost"
        disabled={!value}
        onClick={() => {
          onAdd(Number(value));
          setValue("");
        }}
      >
        Adicionar
      </Button>
      <a className="text-xs text-slate-500 hover:text-teal-700" href="#/treino/exercicios">
        criar exercício novo
      </a>
    </div>
  );
}
