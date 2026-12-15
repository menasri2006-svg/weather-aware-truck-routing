import { useId, useState } from 'react';
import { useAutocomplete } from '../../hooks/useAutocomplete';

/** Accessible combobox: type, pick a suggestion -> {label, lat, lon}. */
export default function LocationInput({ label, value, onChange, error, placeholder, icon }) {
  const id = useId();
  const listId = `${id}-list`;
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const selected = value?.lat != null;
  const { results, loading, error: fetchError } = useAutocomplete(value?.label || '', { enabled: open && !selected });

  const choose = (place) => {
    onChange({ label: place.label, lat: place.lat, lon: place.lon });
    setOpen(false);
    setActive(-1);
  };

  const onKeyDown = (e) => {
    if (!open || results.length === 0) return;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActive((a) => (a + 1) % results.length);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((a) => (a <= 0 ? results.length - 1 : a - 1));
    } else if (e.key === 'Enter' && active >= 0) {
      e.preventDefault();
      choose(results[active]);
    } else if (e.key === 'Escape') {
      setOpen(false);
    }
  };

  const showList = open && !selected && (value?.label || '').trim().length >= 3;

  return (
    <div className={`field location-field ${error ? 'has-error' : ''}`}>
      <label htmlFor={id}>{label}</label>
      <div className="input-wrap">
        <span className="input-icon" aria-hidden="true">{icon}</span>
        <input
          id={id}
          type="text"
          role="combobox"
          autoComplete="off"
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-invalid={Boolean(error)}
          aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
          placeholder={placeholder}
          value={value?.label || ''}
          onChange={(e) => {
            onChange({ label: e.target.value, lat: null, lon: null });
            setOpen(true);
            setActive(-1);
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 150)}
          onKeyDown={onKeyDown}
        />
        {selected && (
          <span className="input-check" title={`${value.lat.toFixed(4)}, ${value.lon.toFixed(4)}`} aria-label="Location selected">
            ✓
          </span>
        )}
        {loading && <span className="input-spinner" aria-label="Searching" />}
      </div>
      {showList && (
        <ul id={listId} role="listbox" className="suggestions">
          {results.map((p, i) => (
            <li
              key={`${p.label}-${p.lat}-${p.lon}`}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? 'active' : ''}
              onMouseDown={(e) => {
                e.preventDefault();
                choose(p);
              }}
            >
              <span className="sugg-label">{p.label}</span>
              <span className="sugg-coords">{p.lat.toFixed(3)}, {p.lon.toFixed(3)}</span>
            </li>
          ))}
          {!loading && results.length === 0 && !fetchError && <li className="muted">No matches yet…</li>}
          {fetchError && <li className="error-text">{fetchError}</li>}
        </ul>
      )}
      {error && <p className="field-error" role="alert">{error}</p>}
    </div>
  );
}
