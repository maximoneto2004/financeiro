import type { FrontendModule } from "../types";
import { greeting, longDate } from "./today";

/** The hub's home: one card per enabled module, each fetching its own data. */
export function TodayPage({ modules }: { modules: FrontendModule[] }) {
  const cards = modules.flatMap((m) => m.today ?? []);
  return (
    <div className="space-y-6">
      <div>
        <p className="text-xl font-semibold">{greeting()}!</p>
        <p className="text-sm text-slate-500 first-letter:uppercase">{longDate()}</p>
      </div>
      {cards.length === 0 ? (
        <p className="text-sm text-slate-500">
          Ligue algum módulo no .env (MODULES) para ver o resumo do dia.
        </p>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {cards.map((card) => (
            <section
              key={card.key}
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
              aria-labelledby={`today-${card.key}`}
            >
              <a
                id={`today-${card.key}`}
                href={`#/${card.route}`}
                className="mb-3 flex items-center justify-between font-semibold hover:text-teal-800"
              >
                {card.title}
                <span className="text-slate-300" aria-hidden>
                  ›
                </span>
              </a>
              {card.render()}
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
