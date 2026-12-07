import { useQuery } from "@tanstack/react-query";
import { api, type Category } from "./api";

export interface CategoryIndex {
  list: Category[];
  byId: Map<number, Category>;
  /** "Alimentação › Delivery" */
  label: (id: number | null | undefined) => string;
  groups: { parent: Category; children: Category[] }[];
}

export function buildCategoryIndex(list: Category[]): CategoryIndex {
  const byId = new Map(list.map((c) => [c.id, c]));
  const parents = list
    .filter((c) => c.parent_id === null)
    .sort((a, b) => a.name.localeCompare(b.name, "pt-BR"));
  const groups = parents.map((parent) => ({
    parent,
    children: list
      .filter((c) => c.parent_id === parent.id)
      .sort((a, b) => a.name.localeCompare(b.name, "pt-BR")),
  }));
  const label = (id: number | null | undefined) => {
    const category = id ? byId.get(id) : undefined;
    if (!category) return "A categorizar";
    const parent = category.parent_id ? byId.get(category.parent_id) : undefined;
    return parent ? `${parent.name} › ${category.name}` : category.name;
  };
  return { list, byId, label, groups };
}

export function useCategories(): CategoryIndex {
  const query = useQuery({ queryKey: ["categories"], queryFn: api.categories, staleTime: 300_000 });
  return buildCategoryIndex(query.data ?? []);
}
