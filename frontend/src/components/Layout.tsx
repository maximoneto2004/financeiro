import type { ReactNode } from "react";
import { addMonths, currentMonth } from "../lib/dates";
import { formatMonth } from "../lib/format";
import { usePersistentState } from "../lib/storage";
import type { Owner } from "../modules/finance/api";
import type { NavSection } from "../modules/nav";
import type { ModulePage } from "../modules/types";
import { AuthBanner, DemoBanner } from "./Banners";
import { Chevron, OwnerToggle } from "./ui";

export function Layout({
  appName,
  sections,
  page,
  apiDown,
  financeEnabled,
  owner,
  onOwnerChange,
  month,
  onMonthChange,
  children,
}: {
  appName: string;
  sections: NavSection[];
  page: ModulePage | undefined;
  apiDown: boolean;
  financeEnabled: boolean;
  owner: Owner;
  onOwnerChange: (owner: Owner) => void;
  month: string;
  onMonthChange: (month: string) => void;
  children: ReactNode;
}) {
  return (
    <div className="min-h-screen lg:flex">
      <aside className="border-b border-slate-200 bg-white lg:sticky lg:top-0 lg:flex lg:h-screen lg:w-60 lg:shrink-0 lg:flex-col lg:overflow-y-auto lg:border-r lg:border-b-0">
        <div className="px-5 py-5">
          <p className="text-lg font-bold tracking-tight text-teal-800">{appName}</p>
          <p className="text-xs text-slate-500">rodando só no seu PC</p>
        </div>
        <SideNav sections={sections} current={page?.route} />
      </aside>
      <main className="min-w-0 flex-1 px-6 py-6">
        <div className="mx-auto max-w-6xl space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <h1 className="text-2xl font-bold tracking-tight">{page?.label ?? appName}</h1>
            <div className="flex flex-wrap items-center gap-3">
              {page?.monthFilter && <MonthPicker value={month} onChange={onMonthChange} />}
              {page?.ownerFilter && <OwnerToggle value={owner} onChange={onOwnerChange} />}
            </div>
          </div>
          {apiDown && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900">
              Não foi possível falar com a API em 127.0.0.1:8000. Ela está rodando?
            </div>
          )}
          {financeEnabled && (
            <>
              <AuthBanner />
              <DemoBanner />
            </>
          )}
          <div className="pt-2">{children}</div>
        </div>
      </main>
    </div>
  );
}

function NavLink({ page, active }: { page: ModulePage; active: boolean }) {
  return (
    <a
      href={`#/${page.route}`}
      aria-current={active ? "page" : undefined}
      className={`block rounded-lg px-3 py-2 text-sm font-medium whitespace-nowrap ${
        active ? "bg-teal-50 text-teal-800" : "text-slate-600 hover:bg-slate-100"
      }`}
    >
      {page.label}
    </a>
  );
}

/** Side menu: Hoje on top, then sections that open and close (remembered), Ajustes last. */
function SideNav({ sections, current }: { sections: NavSection[]; current: string | undefined }) {
  const [closed, setClosed] = usePersistentState<string[]>("nav:closed", []);
  const toggle = (key: string) =>
    setClosed(closed.includes(key) ? closed.filter((k) => k !== key) : [...closed, key]);
  return (
    <nav className="flex gap-2 overflow-x-auto px-3 pb-3 lg:flex-1 lg:flex-col lg:gap-1 lg:pb-6">
      {sections.map((section) => {
        const hasCurrent = section.pages.some((p) => p.route === current);
        if (!section.label)
          return (
            <div key={section.key} className="flex gap-1 lg:mb-2 lg:flex-col">
              {section.pages.map((p) => (
                <NavLink key={p.route} page={p} active={p.route === current} />
              ))}
            </div>
          );
        // The section with the open page never hides it.
        const open = hasCurrent || !closed.includes(section.key);
        return (
          <div
            key={section.key}
            className={`flex gap-1 lg:flex-col ${section.key === "settings" ? "lg:mt-auto lg:border-t lg:border-slate-100 lg:pt-3" : ""}`}
          >
            <button
              type="button"
              onClick={() => toggle(section.key)}
              aria-expanded={open}
              className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-semibold tracking-wide whitespace-nowrap text-slate-500 uppercase hover:bg-slate-100"
            >
              <Chevron open={open} />
              {section.label}
            </button>
            {open && (
              <div className="flex gap-1 lg:flex-col lg:pl-4">
                {section.pages.map((p) => (
                  <NavLink key={p.route} page={p} active={p.route === current} />
                ))}
              </div>
            )}
          </div>
        );
      })}
    </nav>
  );
}

function MonthPicker({ value, onChange }: { value: string; onChange: (month: string) => void }) {
  const step =
    "rounded-md px-3 py-1.5 text-sm font-medium text-slate-600 hover:bg-slate-100 disabled:cursor-not-allowed disabled:text-slate-300 disabled:hover:bg-transparent";
  return (
    <div className="inline-flex items-center rounded-lg border border-slate-200 bg-white p-1 shadow-sm">
      <button
        type="button"
        className={step}
        onClick={() => onChange(addMonths(value, -1))}
        aria-label="Mês anterior"
      >
        ‹
      </button>
      <span className="min-w-36 px-1 text-center text-sm font-medium first-letter:uppercase">
        {formatMonth(value)}
      </span>
      <button
        type="button"
        className={step}
        onClick={() => onChange(addMonths(value, 1))}
        disabled={value >= currentMonth()}
        aria-label="Próximo mês"
      >
        ›
      </button>
    </div>
  );
}
