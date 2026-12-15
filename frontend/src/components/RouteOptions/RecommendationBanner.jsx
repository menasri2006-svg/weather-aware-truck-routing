export default function RecommendationBanner({ recommendation, notes = [] }) {
  if (!recommendation) return null;
  const { status, headline, explanation, confidence, qualifiers } = recommendation;
  const tone = status === 'recommended' ? 'ok' : 'danger';
  return (
    <section className={`recommendation ${tone}`} aria-live="polite" data-testid="recommendation">
      <div className="rec-head">
        <span className="rec-icon" aria-hidden="true">{status === 'recommended' ? '✓' : '⛔'}</span>
        <h2>{headline}</h2>
      </div>
      <p className="rec-explain">{explanation}</p>
      <div className="rec-meta">
        <span className={`confidence ${confidence}`}>Forecast confidence: {confidence}</span>
      </div>
      {(qualifiers.length > 0 || notes.length > 0) && (
        <ul className="rec-qualifiers">
          {qualifiers.map((q) => <li key={q}>{q}</li>)}
          {notes.map((n) => <li key={n} className="note">{n}</li>)}
        </ul>
      )}
    </section>
  );
}
