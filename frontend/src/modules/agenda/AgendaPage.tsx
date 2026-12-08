import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, Card, Empty } from "../../components/ui";
import { toISODate } from "../../lib/dates";
import { formatDate, formatDateTime } from "../../lib/format";
import { agendaApi, hhmm, type AgendaEvent, type AgendaStatus } from "./api";

const DAYS = 14;
const WEEKDAYS = ["domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado"];

function addDays(iso: string, n: number): string {
  const d = new Date(`${iso}T12:00:00`);
  d.setDate(d.getDate() + n);
  return toISODate(d);
}

function dayLabel(iso: string, today: string): string {
  if (iso === today) return "Hoje";
  if (iso === addDays(today, 1)) return "Amanhã";
  const weekday = WEEKDAYS[new Date(`${iso}T12:00:00`).getDay()];
  return `${weekday[0].toUpperCase()}${weekday.slice(1)}, ${formatDate(iso).slice(0, 5)}`;
}

export function AgendaPage() {
  const status = useQuery({ queryKey: ["agenda-status"], queryFn: agendaApi.status });
  const error = new URLSearchParams(window.location.hash.split("?")[1]).get("erro");
  const data = status.data;
  if (!data)
    return <Empty>{status.isError ? "Não consegui carregar a agenda." : "Carregando…"}</Empty>;
  return (
    <div className="space-y-6">
      {error && (
        <p className="rounded-lg bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error === "cancelado"
            ? "A conexão com o Google foi cancelada."
            : "O Google recusou a conexão. Confira as credenciais no .env e tente de novo."}
        </p>
      )}
      {data.connected ? <Upcoming /> : null}
      <ConnectionCard data={data} />
    </div>
  );
}

function Upcoming() {
  const today = toISODate(new Date());
  const events = useQuery({
    queryKey: ["agenda-events", today],
    queryFn: () => agendaApi.events(today, DAYS),
  });
  const list = events.data ?? [];
  const days = Array.from({ length: DAYS }, (_, i) => addDays(today, i));
  const byDay = (day: string) => list.filter((e) => e.start_date <= day && e.end_date >= day);
  return (
    <Card title="Próximos 14 dias">
      {list.length === 0 ? (
        <Empty>Nada marcado nos próximos 14 dias.</Empty>
      ) : (
        <div className="space-y-4">
          {days.map((day) => {
            const items = byDay(day);
            if (!items.length) return null;
            return (
              <div key={day}>
                <p
                  className={`text-sm font-semibold ${day === today ? "text-teal-700" : "text-slate-800"}`}
                >
                  {dayLabel(day, today)}
                </p>
                <ul className="mt-1 divide-y divide-slate-100 text-sm">
                  {items.map((e) => (
                    <EventRow key={`${day}-${e.id}`} event={e} />
                  ))}
                </ul>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}

function EventRow({ event: e }: { event: AgendaEvent }) {
  return (
    <li className="flex items-start gap-3 py-1.5">
      <span
        className="mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full"
        style={{ background: e.color ?? "#94a3b8" }}
        aria-hidden
      />
      <span className="w-24 shrink-0 tabular-nums text-slate-500">
        {e.all_day ? "dia todo" : `${hhmm(e.start)}–${hhmm(e.end)}`}
      </span>
      <span className="min-w-0">
        {e.html_link ? (
          <a
            className="font-medium hover:text-teal-700"
            href={e.html_link}
            target="_blank"
            rel="noreferrer"
          >
            {e.title}
          </a>
        ) : (
          <span className="font-medium">{e.title}</span>
        )}
        <span className="block text-xs text-slate-500">
          {e.calendar}
          {e.location ? ` · ${e.location}` : ""}
        </span>
      </span>
    </li>
  );
}

function ConnectionCard({ data }: { data: AgendaStatus }) {
  const queryClient = useQueryClient();
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["agenda-status"] });
    void queryClient.invalidateQueries({ queryKey: ["agenda-events"] });
  };
  const sync = useMutation({ mutationFn: agendaApi.sync, onSuccess: refresh });
  const disconnect = useMutation({ mutationFn: agendaApi.disconnect, onSuccess: refresh });
  const toggle = useMutation({
    mutationFn: ({ id, selected }: { id: number; selected: boolean }) =>
      agendaApi.setSelected(id, selected),
    onSuccess: () => sync.mutate(),
  });

  if (!data.connected)
    return (
      <Card title="Conectar o Google Agenda">
        <p className="text-sm text-slate-700">
          O jeito mais simples, sem criar nada no Google Cloud: usar o{" "}
          <strong>endereço secreto no formato iCal</strong> de cada agenda.
        </p>
        <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-slate-700">
          <li>
            Abra o Google Agenda no computador, clique na engrenagem e vá em{" "}
            <strong>Configurações</strong>.
          </li>
          <li>
            Na lateral, em “Configurações das minhas agendas”, clique na agenda e depois em{" "}
            <strong>Integrar agenda</strong>.
          </li>
          <li>
            Copie o <strong>Endereço secreto no formato iCal</strong> (termina em{" "}
            <code>basic.ics</code>).
          </li>
          <li>
            Cole no <code>.env</code> em <code>GOOGLE_CALENDAR_ICS_URLS</code> (várias agendas
            separadas por vírgula) e reinicie o sistema.
          </li>
        </ol>
        <p className="mt-3 text-xs text-slate-500">
          Esse link dá leitura da agenda a quem tiver ele: fica só no seu <code>.env</code> e nunca
          aparece nos logs. Se vazar, use “Redefinir” na mesma tela do Google. O Google pode levar
          algumas horas para refletir mudanças nesse link.
        </p>
        <details className="mt-4 text-sm">
          <summary className="cursor-pointer text-slate-600">
            Alternativa: conectar pela conta Google (OAuth)
          </summary>
          {data.configured ? (
            <div className="mt-2">
              <p className="text-slate-600">
                Você vai entrar na sua conta Google e autorizar a leitura da agenda. Atualiza mais
                rápido que o link iCal.
              </p>
              <a
                href={agendaApi.connectUrl}
                className="mt-3 inline-block rounded-lg bg-teal-700 px-3.5 py-2 text-sm font-medium text-white hover:bg-teal-800"
              >
                Conectar com o Google
              </a>
            </div>
          ) : (
            <ol className="mt-2 list-decimal space-y-1 pl-5 text-slate-700">
              <li>
                No Google Cloud Console, crie um projeto e ative a{" "}
                <strong>Google Calendar API</strong>.
              </li>
              <li>
                Em “Tela de permissão OAuth”, escolha Externo, adicione seu e-mail como usuário de
                teste e depois clique em <strong>Publicar app</strong> (senão o acesso expira em 7
                dias).
              </li>
              <li>
                Em Credenciais, crie um <strong>ID do cliente OAuth</strong> do tipo{" "}
                <strong>App para computador</strong>.
              </li>
              <li>
                Copie o ID e a chave secreta para <code>GOOGLE_CLIENT_ID</code> e{" "}
                <code>GOOGLE_CLIENT_SECRET</code> no <code>.env</code>, reinicie e volte aqui.
              </li>
            </ol>
          )}
        </details>
      </Card>
    );

  return (
    <Card
      title={data.source === "ics" ? "Google Agenda (link iCal)" : "Google Agenda"}
      action={
        <div className="flex gap-2">
          <Button disabled={sync.isPending} onClick={() => sync.mutate()}>
            {sync.isPending ? "Atualizando…" : "Atualizar agora"}
          </Button>
          {data.source === "google" && (
            <Button variant="ghost" onClick={() => disconnect.mutate()}>
              Desconectar
            </Button>
          )}
        </div>
      }
    >
      <p className="text-sm text-slate-600">
        {data.last_sync
          ? `Atualizada em ${formatDateTime(data.last_sync)}. Atualiza sozinha a cada 30 minutos.`
          : "Ainda não atualizou: clique em “Atualizar agora”."}
      </p>
      {data.source === "ics" && (
        <p className="mt-1 text-xs text-slate-500">
          Lendo {data.ics_count} link{data.ics_count > 1 ? "s" : ""} de{" "}
          <code>GOOGLE_CALENDAR_ICS_URLS</code>. Para desligar, tire a linha do <code>.env</code>.
        </p>
      )}
      {sync.error && <p className="mt-2 text-sm text-rose-600">{sync.error.message}</p>}
      <p className="mt-4 text-xs font-medium uppercase tracking-wide text-slate-400">
        Agendas mostradas
      </p>
      <ul className="mt-1 space-y-1 text-sm">
        {data.calendars.map((c) => (
          <li key={c.id}>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={c.selected}
                onChange={(e) => toggle.mutate({ id: c.id, selected: e.target.checked })}
              />
              <span
                className="h-2.5 w-2.5 rounded-full"
                style={{ background: c.color ?? "#94a3b8" }}
                aria-hidden
              />
              {c.name}
              {c.primary && <span className="text-xs text-slate-400">(principal)</span>}
            </label>
          </li>
        ))}
      </ul>
    </Card>
  );
}
