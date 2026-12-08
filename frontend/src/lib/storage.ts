import { useCallback, useState } from "react";

/** useState that survives reloads (localStorage), for UI choices like open cards and tabs. */
export function usePersistentState<T>(key: string, initial: T): [T, (value: T) => void] {
  const storageKey = `hub:${key}`;
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = localStorage.getItem(storageKey);
      return raw === null ? initial : (JSON.parse(raw) as T);
    } catch {
      return initial;
    }
  });
  const update = useCallback(
    (next: T) => {
      setValue(next);
      try {
        localStorage.setItem(storageKey, JSON.stringify(next));
      } catch {
        // storage full or blocked: the choice just won't persist
      }
    },
    [storageKey],
  );
  return [value, update];
}
