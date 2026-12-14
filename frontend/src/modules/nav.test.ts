import { describe, expect, it } from "vitest";
import { navSections } from "./nav";
import type { FrontendModule } from "./types";

const page = (route: string, section?: "settings" | "agenda" | "hoje") => ({
  route,
  label: route,
  section,
  render: () => null,
});

describe("navSections", () => {
  it("groups pages by section in a fixed order and drops empty sections", () => {
    const modules: FrontendModule[] = [
      {
        key: "hub",
        label: "Hub",
        core: true,
        pages: [page("hoje", "hoje"), page("relatorios", "settings")],
      },
      {
        key: "finance",
        label: "Finanças",
        pages: [page("financas"), page("financas/regras", "settings")],
      },
      { key: "tasks", label: "Tarefas", pages: [page("tarefas", "agenda")] },
    ];
    const sections = navSections(modules);
    expect(sections.map((s) => s.key)).toEqual(["hoje", "finance", "agenda", "settings"]);
    expect(sections[3].pages.map((p) => p.route)).toEqual(["relatorios", "financas/regras"]);
  });
});
