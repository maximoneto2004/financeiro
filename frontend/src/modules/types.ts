import type { ReactNode } from "react";
import type { Owner } from "./finance/api";

export interface PageContext {
  owner: Owner;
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
}
