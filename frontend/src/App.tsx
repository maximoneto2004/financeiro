import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Layout } from "./components/Layout";
import { coreApi } from "./lib/core";
import { currentMonth } from "./lib/dates";
import { useHashRoute } from "./lib/router";
import type { Owner } from "./modules/finance/api";
import { navSections } from "./modules/nav";
import { allModules } from "./modules/registry";

export default function App() {
  const health = useQuery({ queryKey: ["health"], queryFn: coreApi.health });
  const enabled = new Set(health.data?.modules.map((m) => m.key) ?? []);
  const modules = health.data ? allModules.filter((m) => m.core || enabled.has(m.key)) : [];
  const sections = navSections(modules);
  const pages = sections.flatMap((s) => s.pages);
  const [route] = useHashRoute("hoje");
  const [owner, setOwner] = useState<Owner>("all");
  const [month, setMonth] = useState(currentMonth);

  const page = pages.find((p) => p.route === route) ?? pages[0];

  return (
    <Layout
      appName={health.data?.app_name ?? "Meu Hub"}
      sections={sections}
      page={page}
      apiDown={health.isError}
      financeEnabled={enabled.has("finance")}
      owner={owner}
      onOwnerChange={setOwner}
      month={month}
      onMonthChange={setMonth}
    >
      {page?.render({ owner, month, modules })}
    </Layout>
  );
}
