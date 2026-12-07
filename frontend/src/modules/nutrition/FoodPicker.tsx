import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { nutritionApi, type Food } from "./api";

/** Search box over TACO and your own foods; `initial` lists suggestions before typing. */
export function FoodPicker({
  value,
  initial = [],
  onChange,
}: {
  value: Food | null;
  initial?: Food[];
  onChange: (food: Food) => void;
}) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  useEffect(() => {
    const id = setTimeout(() => setQuery(text), 250);
    return () => clearTimeout(id);
  }, [text]);
  const found = useQuery({
    queryKey: ["nutrition-foods", query],
    queryFn: () => nutritionApi.searchFoods(query),
    enabled: open && query.trim().length >= 2,
  });
  const options = query.trim().length >= 2 ? (found.data ?? []) : initial;

  return (
    <div className="relative">
      <button
        type="button"
        className="w-full truncate rounded-lg border border-slate-200 px-2 py-1.5 text-left text-sm hover:bg-slate-50"
        onClick={() => setOpen(!open)}
      >
        {value ? value.name : <span className="text-rose-600">Escolha o alimento…</span>}
      </button>
      {open && (
        <div className="absolute z-10 mt-1 w-[28rem] max-w-[90vw] rounded-lg border border-slate-200 bg-white p-2 shadow-lg">
          <input
            autoFocus
            placeholder="Buscar na tabela TACO e nos seus alimentos"
            className="w-full rounded-md border border-slate-200 px-2 py-1.5 text-sm"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <ul className="mt-1 max-h-64 overflow-auto text-sm">
            {options.map((f) => (
              <li key={`${f.custom ? "c" : "t"}${f.id}`}>
                <button
                  type="button"
                  className="flex w-full justify-between gap-3 rounded px-2 py-1.5 text-left hover:bg-teal-50"
                  onClick={() => {
                    onChange(f);
                    setOpen(false);
                  }}
                >
                  <span>{f.name}</span>
                  <span className="shrink-0 text-xs text-slate-500">
                    {Math.round(f.kcal)} kcal/100 g
                  </span>
                </button>
              </li>
            ))}
            {found.isError && (
              <li className="px-2 py-2 text-xs text-rose-600">
                Erro na busca: {found.error.message}
              </li>
            )}
            {options.length === 0 && !found.isError && (
              <li className="px-2 py-2 text-xs text-slate-500">
                {query.trim().length >= 2 ? "Nada encontrado." : "Digite para buscar."}
              </li>
            )}
          </ul>
        </div>
      )}
    </div>
  );
}
