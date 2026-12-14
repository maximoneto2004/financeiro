import type { ReactNode } from "react";
import type { Owner } from "./finance/api";

export interface PageContext {
  owner: Owner;
  /** "YYYY-MM" picked in the page header (pages with `monthFilter`). */
  month: string;
  /** The modules turned on (MODULES in .env), in menu order. */
  modules: FrontendModule[];
}

/** Where a page sits in the side menu. Sections are not modules: Tasks live under Agenda,
 * and settings-like pages of every module go to "Ajustes". */
export type SectionKey = "hoje" | "finance" | "agenda" | "training" | "settings";

export interface ModulePage {
  /** Hash route, e.g. "financas/sincronizacao". */
  route: string;
  label: string;
  /** Menu section; defaults to the module's key. */
  section?: SectionKey;
  /** Show the PF / PJ / Tudo filter in the page header. */
  ownerFilter?: boolean;
  /** Show the month picker in the page header. */
  monthFilter?: boolean;
  render: (ctx: PageContext) => ReactNode;
}

export interface FrontendModule {
  key: string;
  label: string;
  /** Hub-level pages, always on (not listed in MODULES). */
  core?: boolean;
  pages: ModulePage[];
}
