import type { ReactNode } from "react";
import type { Owner } from "../modules/finance/api";
import type { FrontendModule, ModulePage } from "../modules/types";
import { AuthBanner, DemoBanner } from "./Banners";
import { OwnerToggle } from "./ui";

export function Layout({
  appName,
  modules,
  page,
  apiDown,
  owner,
  onOwnerChange,
  children,
}: {
  appName: string;
  modules: FrontendModule[];
  page: ModulePage | undefined;
  apiDown: boolean;
  owner: Owner;
  onOwnerChange: (owner: Owner) => void;
  children: ReactNode;
}) {
  const financeEnabled = modules.some((m) => m.key === "finance");
  return (
    <div className="min-h-screen lg:flex">
      <aside className="border-b border-slate-200 bg-white lg:sticky lg:top-0 lg:h-screen lg:w-60 lg:shrink-0 lg:overflow-y-auto lg:border-r lg:border-b-0">
        <div className="px-5 py-5">
          <p className="text-lg font-bold tracking-tight text-teal-800">{appName}</p>
          <p className="text-xs text-slate-500">rodando só no seu PC</p>
        </div>
        <nav className="flex gap-4 overflow-x-auto px-3 pb-3 lg:flex-col lg:pb-6">
          {modules.map((module) => (
            <div key={module.key} className="flex gap-1 lg:flex-col">
              <p className="hidden px-3 pt-1 pb-1 text-xs font-semibold tracking-wide text-slate-400 uppercase lg:block">
                {module.label}
              </p>
              {module.pages.map((item) => (
                <a
                  key={item.route}
                  href={`#/${item.route}`}
                  className={`rounded-lg px-3 py-2 text-sm font-medium whitespace-nowrap ${
                    page?.route === item.route
                      ? "bg-teal-50 text-teal-800"
                      : "text-slate-600 hover:bg-slate-100"
                  }`}
                >
                  {item.label}
                </a>
              ))}
            </div>
          ))}
        </nav>
      </aside>
      <main className="min-w-0 flex-1 px-6 py-6">
        <div className="mx-auto max-w-6xl space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <h1 className="text-2xl font-bold tracking-tight">{page?.label ?? appName}</h1>
            {page?.ownerFilter && <OwnerToggle value={owner} onChange={onOwnerChange} />}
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
