import { useState } from "react";
import { Layout, type NavItem } from "./components/Layout";
import type { Owner } from "./lib/api";
import { useHashRoute } from "./lib/router";
import { HomePage } from "./pages/HomePage";
import { SyncPage } from "./pages/SyncPage";

const nav: NavItem[] = [
  { route: "inicio", label: "Início", ownerFilter: true },
  { route: "sincronizacao", label: "Sincronização" },
];

export default function App() {
  const [route] = useHashRoute("inicio");
  const [owner, setOwner] = useState<Owner>("all");

  let page;
  switch (route) {
    case "sincronizacao":
      page = <SyncPage />;
      break;
    default:
      page = <HomePage owner={owner} />;
  }

  return (
    <Layout
      nav={nav}
      route={nav.some((n) => n.route === route) ? route : "inicio"}
      owner={owner}
      onOwnerChange={setOwner}
    >
      {page}
    </Layout>
  );
}
