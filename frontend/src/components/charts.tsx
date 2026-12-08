import { useState, type ReactNode } from "react";
import {
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Sankey,
  Tooltip,
  type SankeyLinkProps,
  type SankeyNodeProps,
} from "recharts";
import { type DonutSlice, BLUE_RAMP, inkOn, rampColor, share } from "../lib/chartTheme";
import { formatBRL, formatCompactBRL } from "../lib/format";

/**
 * Donut with a legend that doubles as the table view (name, value, share). Hovering a row
 * highlights its slice; clicking calls `onSelect` (used for drill-down).
 */
export function Donut({
  slices,
  centerLabel,
  format = formatBRL,
  onSelect,
  selectable,
  emptyText = "Nada neste período.",
}: {
  slices: DonutSlice[];
  centerLabel: string;
  format?: (value: number) => string;
  onSelect?: (key: string) => void;
  selectable?: (key: string) => boolean;
  emptyText?: string;
}) {
  const [hover, setHover] = useState<string | null>(null);
  const total = slices.reduce((sum, s) => sum + s.cents, 0);
  if (!total) return <p className="py-8 text-center text-sm text-slate-500">{emptyText}</p>;
  return (
    <div className="@container">
      <div className="flex flex-col items-center gap-5 @lg:flex-row @lg:items-start">
        <div className="relative h-52 w-52 shrink-0" role="img" aria-label={centerLabel}>
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={slices}
                dataKey="cents"
                nameKey="label"
                innerRadius="62%"
                outerRadius="96%"
                startAngle={90}
                endAngle={-270}
                stroke="#ffffff"
                strokeWidth={2}
                isAnimationActive={false}
                onMouseEnter={(_, index) => setHover(slices[index]?.key ?? null)}
                onMouseLeave={() => setHover(null)}
                onClick={(_, index) => {
                  const key = slices[index]?.key;
                  if (key && onSelect && (!selectable || selectable(key))) onSelect(key);
                }}
              >
                {slices.map((s) => (
                  <Cell
                    key={s.key}
                    fill={s.color}
                    fillOpacity={hover && hover !== s.key ? 0.35 : 1}
                    cursor={onSelect && (!selectable || selectable(s.key)) ? "pointer" : undefined}
                  />
                ))}
              </Pie>
              <Tooltip
                formatter={(value, name) => [
                  `${format(Number(value))} · ${share(Number(value), total)}`,
                  name,
                ]}
              />
            </PieChart>
          </ResponsiveContainer>
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
            <span className="text-xs text-slate-500">{centerLabel}</span>
            <span className="text-lg font-semibold tabular-nums">{format(total)}</span>
          </div>
        </div>
        <ul className="w-full min-w-0 flex-1 space-y-0.5 text-sm">
          {slices.map((s) => {
            const clickable = onSelect && (!selectable || selectable(s.key));
            const row = (
              <>
                <span
                  className="h-3 w-3 shrink-0 rounded-sm"
                  style={{ backgroundColor: s.color }}
                />
                <span className="min-w-0 flex-1 truncate">{s.label}</span>
                <span className="tabular-nums">{format(s.cents)}</span>
                <span className="w-12 text-right text-xs text-slate-500 tabular-nums">
                  {share(s.cents, total)}
                </span>
                <span className="w-3 text-slate-400">{clickable ? "›" : ""}</span>
              </>
            );
            return (
              <li
                key={s.key}
                onMouseEnter={() => setHover(s.key)}
                onMouseLeave={() => setHover(null)}
              >
                {clickable ? (
                  <button
                    type="button"
                    onClick={() => onSelect(s.key)}
                    className={`flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left hover:bg-slate-50 ${hover === s.key ? "bg-slate-50" : ""}`}
                  >
                    {row}
                  </button>
                ) : (
                  <div
                    className={`flex items-center gap-2 rounded-md px-2 py-1.5 ${hover === s.key ? "bg-slate-50" : ""}`}
                  >
                    {row}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}

export interface FlowNode {
  name: string;
  color: string;
}

export interface FlowLink {
  source: number;
  target: number;
  value: number;
}

type FlowPayload = { name: string; color?: string; value: number; depth: number };

/** Sankey "where the money came from and where it went". Labels sit outside the columns. */
export function FlowChart({
  nodes,
  links,
  ariaLabel,
}: {
  nodes: FlowNode[];
  links: FlowLink[];
  ariaLabel: string;
}) {
  // Room for two text lines per node in the busiest column.
  const sources = new Set(links.map((l) => l.source));
  const targets = new Set(links.map((l) => l.target));
  const leaves = nodes.filter((_, i) => targets.has(i) && !sources.has(i)).length;
  const roots = nodes.filter((_, i) => sources.has(i) && !targets.has(i)).length;
  const height = Math.max(300, 44 * Math.max(leaves, roots) + 80);
  const maxDepth = 2;
  const renderNode = (props: SankeyNodeProps): ReactNode => {
    const { x, y, width, height: h, payload } = props;
    const p = payload as unknown as FlowPayload;
    const isLeft = p.depth === 0;
    const isRight = p.depth === maxDepth;
    const tx = isLeft ? x - 8 : isRight ? x + width + 8 : x + width / 2;
    const anchor = isLeft ? "end" : isRight ? "start" : "middle";
    const ty = isLeft || isRight ? y + h / 2 : y - 18;
    return (
      <g>
        <rect
          x={x}
          y={y}
          width={width}
          height={Math.max(h, 1)}
          rx={2}
          fill={p.color ?? "#94a3b8"}
        />
        <text x={tx} y={ty} textAnchor={anchor} fontSize={12} fill="#334155">
          <tspan fontWeight={600}>{p.name}</tspan>
          <tspan x={tx} dy={14} fill="#64748b">
            {formatBRL(p.value)}
          </tspan>
        </text>
      </g>
    );
  };
  const renderLink = (props: SankeyLinkProps) => {
    const {
      sourceX,
      targetX,
      sourceY,
      targetY,
      sourceControlX,
      targetControlX,
      linkWidth,
      payload,
    } = props;
    const color =
      (payload.target as unknown as FlowPayload).depth === maxDepth
        ? (payload.target as unknown as FlowPayload).color
        : (payload.source as unknown as FlowPayload).color;
    return (
      <path
        d={`M${sourceX},${sourceY} C${sourceControlX},${sourceY} ${targetControlX},${targetY} ${targetX},${targetY}`}
        fill="none"
        stroke={color ?? "#94a3b8"}
        strokeOpacity={0.28}
        strokeWidth={Math.max(linkWidth, 1)}
      />
    );
  };
  return (
    <div className="overflow-x-auto">
      <div className="min-w-[620px]" style={{ height }} role="img" aria-label={ariaLabel}>
        <ResponsiveContainer width="100%" height="100%">
          <Sankey
            data={{ nodes, links }}
            node={renderNode}
            link={renderLink}
            nodePadding={30}
            nodeWidth={10}
            iterations={32}
            margin={{ top: 28, right: 150, bottom: 24, left: 150 }}
          >
            <Tooltip formatter={(value) => formatBRL(Number(value))} />
          </Sankey>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

const WEEK_HEADER = ["S", "T", "Q", "Q", "S", "S", "D"];

/** Month calendar colored by how much was spent each day (sequential blue). */
export function SpendingCalendar({
  days,
  today,
}: {
  days: { day: string; expense_cents: number; count: number }[];
  today: string;
}) {
  if (!days.length) return null;
  const first = new Date(`${days[0].day}T12:00:00`);
  const offset = (first.getDay() + 6) % 7; // Monday first
  const max = Math.max(...days.map((d) => d.expense_cents));
  return (
    <div>
      <div className="grid grid-cols-7 gap-1 text-center text-xs text-slate-500">
        {WEEK_HEADER.map((d, i) => (
          <span key={i}>{d}</span>
        ))}
      </div>
      <div className="mt-1 grid grid-cols-7 gap-1">
        {Array.from({ length: offset }, (_, i) => (
          <span key={`pad-${i}`} />
        ))}
        {days.map((d) => {
          const future = d.day > today;
          const bg = future ? "#ffffff" : rampColor(d.expense_cents, max);
          return (
            <div
              key={d.day}
              title={`${d.day.slice(8, 10)}/${d.day.slice(5, 7)}: ${formatBRL(d.expense_cents)} em ${d.count} gasto(s)`}
              className={`flex aspect-square flex-col justify-between rounded-md p-1 text-[11px] leading-none sm:p-1.5 ${future ? "border border-dashed border-slate-200" : ""} ${d.day === today ? "ring-2 ring-teal-600" : ""}`}
              style={{ backgroundColor: bg, color: future ? "#94a3b8" : inkOn(bg) }}
            >
              <span>{Number(d.day.slice(8, 10))}</span>
              {!future && d.expense_cents > 0 && (
                <span className="hidden truncate text-right font-medium tabular-nums sm:block">
                  {formatCompactBRL(d.expense_cents)}
                </span>
              )}
            </div>
          );
        })}
      </div>
      <div className="mt-3 flex items-center gap-1 text-xs text-slate-500">
        menos
        {BLUE_RAMP.map((c) => (
          <span key={c} className="h-3 w-4 rounded-sm" style={{ backgroundColor: c }} />
        ))}
        mais
      </div>
    </div>
  );
}
