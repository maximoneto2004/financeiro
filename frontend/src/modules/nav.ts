import type { FrontendModule, ModulePage, SectionKey } from "./types";

export interface NavSection {
  key: SectionKey;
  /** Empty for the top section (Hoje), which has no header and never collapses. */
  label: string;
  pages: ModulePage[];
}

const SECTIONS: { key: SectionKey; label: string }[] = [
  { key: "hoje", label: "" },
  { key: "finance", label: "Finanças" },
  { key: "agenda", label: "Agenda" },
  { key: "training", label: "Treino" },
  { key: "settings", label: "Ajustes" },
];

/** Groups the enabled modules' pages into the side menu's sections, in a fixed order. */
export function navSections(modules: FrontendModule[]): NavSection[] {
  const pages = modules.flatMap((m) =>
    m.pages.map((p) => ({ ...p, section: p.section ?? (m.key as SectionKey) })),
  );
  return SECTIONS.map((s) => ({ ...s, pages: pages.filter((p) => p.section === s.key) })).filter(
    (s) => s.pages.length > 0,
  );
}
