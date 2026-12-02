import { useCallback, useEffect, useRef, useState } from "react";

/** Load once (and on demand): { data, error, loading, reload }. */
export function useAsync(fn, deps = []) {
  const [st, setSt] = useState({ data: null, error: null, loading: true });
  const latest = useRef(0);          // a slow earlier request must not overwrite a newer one
  const run = useCallback(() => {
    const id = ++latest.current;
    const set = (v) => { if (id === latest.current) setSt(v); };
    setSt((s) => ({ ...s, loading: true, error: null }));
    return fn().then(
      (data) => set({ data, error: null, loading: false }),
      (e) => set({ data: null, error: e.message || String(e), loading: false }),
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => { run(); }, [run]);
  return { ...st, reload: run };
}
