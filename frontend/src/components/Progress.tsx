export function ProgressBar({
  share,
  tone = "teal",
  className = "",
}: {
  share: number;
  tone?: "teal" | "amber" | "rose" | "sky";
  className?: string;
}) {
  const colors = {
    teal: "bg-teal-600",
    amber: "bg-amber-500",
    rose: "bg-rose-600",
    sky: "bg-sky-600",
  };
  return (
    <div
      className={`h-2 overflow-hidden rounded-full bg-slate-100 ${className}`}
      role="progressbar"
      aria-valuenow={share}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <div
        className={`h-full rounded-full ${colors[tone]}`}
        style={{ width: `${Math.max(0, Math.min(100, share))}%` }}
      />
    </div>
  );
}
