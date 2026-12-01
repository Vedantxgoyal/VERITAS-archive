import { useState } from "react";

const KEY = "veritas.bookmarks";
type Store = Record<string, number[]>;

function read(): Store {
  try {
    const value: unknown = JSON.parse(window.localStorage.getItem(KEY) ?? "{}");
    return value && typeof value === "object" ? (value as Store) : {};
  } catch {
    return {};
  }
}

/**
 * Bookmarked passages of one text, identified by its fingerprint. Only the fingerprint and the passage start
 * positions are kept, in this browser; no filing text is stored.
 */
export function useBookmarks(textSha: string) {
  const [store, setStore] = useState<Store>(read);
  const [failed, setFailed] = useState(false);
  const marked = new Set(Array.isArray(store[textSha]) ? store[textSha] : []);

  const toggle = (start: number) => {
    const next = new Set(marked);
    if (!next.delete(start)) next.add(start);
    const all = { ...read(), [textSha]: [...next].sort((a, b) => a - b) };
    if (next.size === 0) delete all[textSha];
    setStore(all);
    try {
      window.localStorage.setItem(KEY, JSON.stringify(all));
      setFailed(false);
    } catch {
      setFailed(true);
    }
  };

  return { marked, toggle, failed };
}
