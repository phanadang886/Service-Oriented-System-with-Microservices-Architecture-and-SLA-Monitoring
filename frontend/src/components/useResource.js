import { useCallback, useEffect, useState } from 'react';

export function useResource(load, enabled = true) {
  const [request, setRequest] = useState({});
  const [result, setResult] = useState(null);
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    load(controller.signal).then(data => {
      if (!controller.signal.aborted) setResult({ load, request, data });
    }).catch(error => {
      if (!controller.signal.aborted) setResult({ load, request, error });
    });
    return () => controller.abort();
  }, [load, enabled, request]);
  const current = enabled && result?.load === load && result.request === request ? result : null;
  const previous = enabled && result?.load === load ? result?.data : undefined;
  const reload = useCallback(() => setRequest({}), []);
  return { data: current?.data ?? previous, error: current?.error, loading: enabled && !current, reload };
}
