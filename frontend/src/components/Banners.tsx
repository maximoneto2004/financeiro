import { useQuery } from "@tanstack/react-query";
import { api } from "../modules/finance/api";
import { formatDate } from "../lib/format";

const renewSteps = (
  <ol className="mt-2 list-decimal space-y-0.5 pl-5">
    <li>Entre no dashboard da Pluggy com o mesmo e-mail do Meu Pluggy.</li>
    <li>
      Abra Applications → sua aplicação → Demo → Connect Account e escolha o conector{" "}
      <strong>MeuPluggy</strong>.
    </li>
    <li>Autorize de novo e copie o itemId em Connected Items.</li>
    <li>
      Se o itemId mudou, atualize <code>PLUGGY_ITEM_IDS</code> no <code>.env</code> e reinicie o
      sistema. O histórico é reaproveitado.
    </li>
  </ol>
);

export function AuthBanner() {
  const status = useQuery({ queryKey: ["sync-status"], queryFn: api.syncStatus });
  const items = status.data?.items ?? [];
  const expired = items.filter((item) => item.expired);
  const soon = items.filter((item) => item.expires_soon);
  if (expired.length) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900">
        <strong>A autorização do Meu Pluggy expirou</strong> para{" "}
        {expired.map((item) => item.connector_name ?? item.item_id.slice(0, 8)).join(", ")}. Sem
        renovar, as sincronizações voltam vazias.
        {renewSteps}
      </div>
    );
  }
  if (soon.length) {
    return (
      <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
        A autorização do Meu Pluggy vence em breve:{" "}
        {soon
          .map(
            (item) =>
              `${item.connector_name ?? item.item_id.slice(0, 8)} (${formatDate(item.consent_expires_at ?? "")})`,
          )
          .join(", ")}
        . Renove antes para não perder dias de dados.
        {renewSteps}
      </div>
    );
  }
  return null;
}

export function DemoBanner() {
  const info = useQuery({ queryKey: ["finance-info"], queryFn: api.info });
  if (!info.data?.demo_data) return null;
  return (
    <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
      Você está vendo <strong>dados fictícios de demonstração</strong>. Eles somem sozinhos na
      primeira sincronização real, ou com{" "}
      <code className="rounded bg-amber-100 px-1">python scripts/dev.py --clear-demo</code>.
    </div>
  );
}
