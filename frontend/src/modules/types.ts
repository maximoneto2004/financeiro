import type { ReactNode } from "react";
import type { Owner } from "./finance/api";

export interface PageContext {
  owner: Owner;
  /** The modules turned on (MODULES in .env), in menu order. */
  modules: FrontendModule[];
}

/** A card the module shows on the "Hoje" page. */
export interface TodayCard {
  key: string;
  title: string;
  /** Page the card's title links to. */
  route: string;
  render: () => ReactNode;
}

export interface ModulePage {
  /** Hash route, e.g. "financas/sincronizacao". */
  route: string;
  label: string;
  /** Show the PF / PJ / Tudo filter on this page. */
  ownerFilter?: boolean;
  render: (ctx: PageContext) => ReactNode;
}

export interface FrontendModule {
  key: string;
  label: string;
  /** Hub-level pages, always on (not listed in MODULES). */
  core?: boolean;
  pages: ModulePage[];
  today?: TodayCard[];
}
