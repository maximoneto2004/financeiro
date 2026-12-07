import type { CategoryIndex } from "./categoryIndex";

export function CategorySelect({
  value,
  onChange,
  index,
  placeholder,
  className = "",
}: {
  value: number | null | undefined;
  onChange: (id: number | undefined) => void;
  index: CategoryIndex;
  placeholder?: string;
  className?: string;
}) {
  return (
    <select
      value={value ?? ""}
      onChange={(event) => onChange(event.target.value ? Number(event.target.value) : undefined)}
      className={`rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm ${className}`}
    >
      {placeholder !== undefined && <option value="">{placeholder}</option>}
      {index.groups.map(({ parent, children }) =>
        children.length ? (
          <optgroup key={parent.id} label={parent.name}>
            <option value={parent.id}>{parent.name} (geral)</option>
            {children.map((child) => (
              <option key={child.id} value={child.id}>
                {child.name}
              </option>
            ))}
          </optgroup>
        ) : (
          <option key={parent.id} value={parent.id}>
            {parent.name}
          </option>
        ),
      )}
    </select>
  );
}

export function CategoryDot({ color }: { color: string | undefined }) {
  return (
    <span
      className="inline-block h-2 w-2 shrink-0 rounded-full"
      style={{ backgroundColor: color ?? "#a1a1aa" }}
    />
  );
}
