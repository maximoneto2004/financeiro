import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Card } from "../../components/ui";
import { formatBRL } from "../../lib/format";
import { api, type AiSuggestion } from "./api";

const providerName: Record<string, string> = {
  ollama: "Ollama (no seu computador)",
  anthropic: "Claude (chave no .env)",
  openai: "OpenAI (chave no .env)",
};

/** Asks the configured model to categorize what is still "A categorizar"; nothing is saved
 * until the user accepts. */
export function AiSuggestions() {
  const queryClient = useQueryClient();
  const status = useQuery({ queryKey: ["ai-status"], queryFn: api.aiStatus });
  const [items, setItems] = useState<AiSuggestion[] | null>(null);
  const [chosen, setChosen] = useState<Set<number>>(new Set());
  const suggest = useMutation({
    mutationFn: () => api.aiSuggest(),
    onSuccess: (data) => {
      setItems(data.suggestions);
      setChosen(
        new Set(data.suggestions.filter((s) => s.confidence >= 0.7).map((s) => s.transaction_id)),
      );
    },
  });
  const accept = useMutation({
    mutationFn: () =>
      api.aiAccept(
        (items ?? [])
          .filter((s) => chosen.has(s.transaction_id))
          .map(({ transaction_id, category_id }) => ({ transaction_id, category_id })),
      ),
    onSuccess: () => {
      setItems(null);
      void queryClient.invalidateQueries({ queryKey: ["transactions"] });
    },
  });

  const info = status.data;
  if (!info || info.provider === null) return null;
  const label = providerName[info.provider] ?? info.provider;

  return (
    <Card
      title="Sugestões da IA"
      action={
        <Button
          onClick={() => suggest.mutate()}
          disabled={suggest.isPending || (info.local && !info.available)}
        >
          {suggest.isPending ? "Pensando…" : "Sugerir categorias"}
        </Button>
      }
    >
      <p className="text-xs text-slate-500">
        {label} · modelo {info.model}.{" "}
        {info.local && !info.available
          ? "O Ollama não está rodando: instale em ollama.com e rode `ollama pull " +
            info.model +
            "`."
          : "Nada é salvo antes de você aceitar."}
      </p>
      {suggest.error && <p className="mt-2 text-sm text-rose-600">{suggest.error.message}</p>}
      {items && items.length === 0 && (
        <p className="mt-3 text-sm text-slate-600">Nenhuma sugestão desta vez.</p>
      )}
      {items && items.length > 0 && (
        <>
          <ul className="mt-3 divide-y divide-slate-100 text-sm">
            {items.map((s) => (
              <li key={s.transaction_id} className="flex items-center gap-3 py-2">
                <input
                  type="checkbox"
                  aria-label={`Aceitar ${s.description}`}
                  checked={chosen.has(s.transaction_id)}
                  onChange={() => {
                    const next = new Set(chosen);
                    if (next.has(s.transaction_id)) next.delete(s.transaction_id);
                    else next.add(s.transaction_id);
                    setChosen(next);
                  }}
                />
                <span className="min-w-0 flex-1 truncate">{s.description}</span>
                <span className="text-slate-500">{formatBRL(s.amount_cents)}</span>
                <span className="font-medium">{s.category_path.replace("/", " › ")}</span>
                <span className="w-12 text-right text-xs text-slate-500">
                  {Math.round(s.confidence * 100)}%
                </span>
              </li>
            ))}
          </ul>
          <div className="mt-3 flex gap-2">
            <Button onClick={() => accept.mutate()} disabled={!chosen.size || accept.isPending}>
              Aceitar {chosen.size}
            </Button>
            <Button variant="ghost" onClick={() => setItems(null)}>
              Descartar
            </Button>
          </div>
        </>
      )}
    </Card>
  );
}
