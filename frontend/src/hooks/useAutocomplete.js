import { useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

/**
 * Debounced address autocomplete. Cancels stale requests (AbortController),
 * skips queries shorter than 3 characters and memoises results per query.
 */
export function useAutocomplete(query, { enabled = true, delay = 300 } = {}) {
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const cache = useRef(new Map());

  useEffect(() => {
    const q = (query || '').trim();
    if (!enabled || q.length < 3) {
      setResults([]);
      setLoading(false);
      setError(null);
      return undefined;
    }
    const key = q.toLowerCase();
    if (cache.current.has(key)) {
      setResults(cache.current.get(key));
      setError(null);
      return undefined;
    }
    const ctrl = new AbortController();
    const timer = setTimeout(async () => {
      setLoading(true);
      try {
        const data = await api.autocomplete(q, ctrl.signal);
        cache.current.set(key, data.results);
        setResults(data.results);
        setError(null);
      } catch (err) {
        if (err.name !== 'AbortError') {
          setResults([]);
          setError(err.message);
        }
      } finally {
        if (!ctrl.signal.aborted) setLoading(false);
      }
    }, delay);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [query, enabled, delay]);

  return { results, loading, error };
}
