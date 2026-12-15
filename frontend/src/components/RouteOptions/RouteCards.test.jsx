import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { analysis } from '../../test/helpers';
import RecommendationBanner from './RecommendationBanner';
import RouteCards from './RouteCards';

describe('Recommendation display', () => {
  it('lists routes in rank order with metrics, reasons and the recommended tag', () => {
    render(<RouteCards routes={analysis.routes} selectedRouteId={analysis.routes[0].id}
      recommendedId={analysis.recommendation.route_id} timeZone="America/Chicago" onSelect={vi.fn()} />);
    const cards = screen.getAllByRole('button', { pressed: undefined });
    expect(cards).toHaveLength(3);
    analysis.routes.forEach((r, i) => {
      const card = within(cards[i]);
      expect(card.getByText(`#${r.ranking.rank}`)).toBeInTheDocument();
      expect(card.getByText(r.ranking.reason)).toBeInTheDocument();
      expect(card.getByText('Severe mi').nextSibling).toHaveTextContent(r.risk.severe_miles.toFixed(1));
    });
    expect(within(cards[0]).getByText('Recommended')).toBeInTheDocument();
  });

  it('flags routes with No Travel segments prominently', () => {
    render(<RouteCards routes={analysis.routes} selectedRouteId={null} recommendedId={null} timeZone="UTC" onSelect={vi.fn()} />);
    const nt = analysis.routes.filter((r) => r.risk.no_travel_miles > 0);
    expect(screen.getAllByText('No Travel segments')).toHaveLength(nt.length);
  });

  it('selecting a card reports the route id', async () => {
    const onSelect = vi.fn();
    render(<RouteCards routes={analysis.routes} selectedRouteId={analysis.routes[0].id} recommendedId={null} timeZone="UTC" onSelect={onSelect} />);
    await userEvent.click(screen.getByTestId(`route-card-${analysis.routes[2].id}`));
    expect(onSelect).toHaveBeenCalledWith(analysis.routes[2].id);
  });

  it('shows "no safe option" without recommending a route', () => {
    render(<RecommendationBanner recommendation={{
      status: 'no_safe_option', route_id: null, headline: 'No safe route at this departure time',
      explanation: 'Every route crosses No Travel conditions.', confidence: 'high', qualifiers: [],
    }} />);
    expect(screen.getByText('No safe route at this departure time')).toBeInTheDocument();
    expect(screen.queryByText(/Recommended:/)).not.toBeInTheDocument();
  });

  it('shows forecast qualifiers and confidence', () => {
    render(<RecommendationBanner recommendation={{
      status: 'recommended', route_id: 'route-1', headline: 'Recommended: Route A', explanation: 'x',
      confidence: 'low', qualifiers: ['Forecast covers 60% of Route A'],
    }} notes={['OSRM returned 1 distinct route(s) natively']} />);
    expect(screen.getByText(/confidence: low/i)).toBeInTheDocument();
    expect(screen.getByText('Forecast covers 60% of Route A')).toBeInTheDocument();
    expect(screen.getByText(/natively/)).toBeInTheDocument();
  });
});
