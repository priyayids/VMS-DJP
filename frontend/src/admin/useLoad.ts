import { useCallback, useEffect, useState } from "react";
import { errorMessage } from "../api/errors";

/** Load data for a page; `reload()` after a change. Errors become a readable message. */
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback(fn, deps);
  useEffect(() => {
    let alive = true;
    load()
      .then((d) => alive && (setData(d), setError("")))
      .catch((e) => alive && setError(errorMessage(e)));
    return () => {
      alive = false;
    };
  }, [load, tick]);
  return { data, error, reload: () => setTick((n) => n + 1) };
}
