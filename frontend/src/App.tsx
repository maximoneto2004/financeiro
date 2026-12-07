import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Layout } from "./components/Layout";
import { coreApi } from "./lib/core";
import { useHashRoute } from "./lib/router";
import type { Owner } from "./modules/finance/api";
import { allModules } from "./modules/registry";

export default function App() {
  const health = useQuery({ queryKey: ["health"], queryFn: coreApi.health });
  const enabled = new Set(health.data?.modules.map((m) => m.key) ?? []);
  const modules = health.data ? allModules.filter((m) => m.core || enabled.has(m.key)) : [];
  const pages = modules.flatMap((m) => m.pages);
  const [route] = useHashRoute(pages[0]?.route ?? "hoje");
  const [owner, setOwner] = useState<Owner>("all");

  const page = pages.find((p) => p.route === route) ?? pages[0];

  return (
    <Layout
      appName={health.data?.app_name ?? "Meu Hub"}
      modules={modules}
      page={page}
      apiDown={health.isError}
      owner={owner}
      onOwnerChange={setOwner}
    >
      {page?.render({ owner, modules })}
    </Layout>
  );
}
