import { useCallback, useEffect, useState } from "react";
import { messageOf } from "@/api/client";

/**
 * Loads data for a page: loading, error and retry. A reply for an earlier `key` is ignored, and data from
 * an earlier key is never shown under the new one.
 */
export function useRequest<T>(key: string, load: () => Promise<T>) {
  const [state, setState] = useState<{ key: string; data: T | null; error: string | null }>({ key, data: null, error: null });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    setState({ key, data: null, error: null });
    load()
      .then((data) => current && setState({ key, data, error: null }))
      .catch((e) => current && setState({ key, data: null, error: messageOf(e) }));
    return () => {
      current = false;
    };
    // `load` is identified by `key`, so a new function on every render does not refetch
  }, [key, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  const fresh = state.key === key;
  return { data: fresh ? state.data : null, error: fresh ? state.error : null, retry };
}
