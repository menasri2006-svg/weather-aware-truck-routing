import { useCallback, useRef, useState } from 'react';
import { api } from '../services/api';

/**
 * Runs /api/routes/analyze/.
 * - identical payload while in flight -> no second request
 * - new payload -> previous request aborted
 * - recent results memoised (switching the sampling interval back is instant)
 */
export function useTripAnalysis() {
  const [state, setState] = useState({ status: 'idle', data: null, error: null, payload: null });
  const inflight = useRef({ key: null, ctrl: null });
  const memo = useRef(new Map());

  const run = useCallback(async (payload) => {
    const key = JSON.stringify(payload);
    if (inflight.current.key === key) return;
    if (memo.current.has(key)) {
      inflight.current.ctrl?.abort();
      inflight.current = { key: null, ctrl: null };
      setState({ status: 'success', data: memo.current.get(key), error: null, payload });
      return;
    }
    inflight.current.ctrl?.abort();
    const ctrl = new AbortController();
    inflight.current = { key, ctrl };
    setState((s) => ({ ...s, status: 'loading', error: null, payload }));
    try {
      const data = await api.analyze(payload, ctrl.signal);
      memo.current.set(key, data);
      if (memo.current.size > 8) memo.current.delete(memo.current.keys().next().value);
      setState({ status: 'success', data, error: null, payload });
    } catch (err) {
      if (err.name === 'AbortError') return;
      setState((s) => ({ ...s, status: 'error', error: err }));
    } finally {
      if (inflight.current.ctrl === ctrl) inflight.current = { key: null, ctrl: null };
    }
  }, []);

  return { ...state, run };
}
