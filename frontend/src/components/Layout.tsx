import type { ReactNode } from "react";
import type { Owner } from "../lib/api";
import { AuthBanner, DemoBanner } from "./Banners";
import { OwnerToggle } from "./ui";

export interface NavItem {
  route: string;
  label: string;
  /** Show the PF / PJ / Tudo filter on this page. */
  ownerFilter?: boolean;
}

export function Layout({
  nav,
  route,
  owner,
  onOwnerChange,
  children,
}: {
  nav: NavItem[];
  route: string;
  owner: Owner;
  onOwnerChange: (owner: Owner) => void;
  children: ReactNode;
}) {
  return (
    <div className="min-h-screen lg:flex">
      <aside className="border-b border-slate-200 bg-white lg:sticky lg:top-0 lg:h-screen lg:w-56 lg:shrink-0 lg:border-r lg:border-b-0">
        <div className="px-5 py-5">
          <p className="text-lg font-bold tracking-tight text-teal-800">Financeiro</p>
          <p className="text-xs text-slate-500">rodando só no seu PC</p>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-3 pb-3 lg:flex-col lg:pb-0">
          {nav.map((item) => (
            <a
              key={item.route}
              href={`#/${item.route}`}
              className={`rounded-lg px-3 py-2 text-sm font-medium whitespace-nowrap ${
                route === item.route
                  ? "bg-teal-50 text-teal-800"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              {item.label}
            </a>
          ))}
        </nav>
      </aside>
      <main className="min-w-0 flex-1 px-6 py-6">
        <div className="mx-auto max-w-6xl space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <h1 className="text-2xl font-bold tracking-tight">
              {nav.find((item) => item.route === route)?.label}
            </h1>
            {nav.find((item) => item.route === route)?.ownerFilter && (
              <OwnerToggle value={owner} onChange={onOwnerChange} />
            )}
          </div>
          <AuthBanner />
          <DemoBanner />
          <div className="pt-2">{children}</div>
        </div>
      </main>
    </div>
  );
}
