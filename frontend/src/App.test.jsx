import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import App from './App';
import { analysis, callsTo, mockFetch } from './test/helpers';
import { calls, instances } from './test/maplibreMock';

async function fillAndSubmit(user) {
  for (const [label, text, opt] of [['Origin', 'Chica', 'Chicago'], ['Destination', 'Denv', 'Denver']]) {
    await user.type(screen.getByRole('combobox', { name: label }), text);
    fireEvent.mouseDown(await screen.findByRole('option', { name: new RegExp(opt) }, { timeout: 2000 }));
  }
  await user.click(screen.getByRole('button', { name: 'Analyze routes' }));
}

describe('App end-to-end (mocked API)', () => {
  beforeEach(() => { calls.length = 0; instances.length = 0; });

  it('runs the journey: input -> 3 routes -> recommendation -> route switch -> slider -> popup', async () => {
    const fetchFn = mockFetch();
    const user = userEvent.setup();
    render(<App />);
    await fillAndSubmit(user);

    const rec = await screen.findByTestId('recommendation');
    expect(within(rec).getByText(analysis.recommendation.headline)).toBeInTheDocument();
    expect(screen.getByText('SYNTHETIC DATA', { exact: false })).toBeInTheDocument();
    expect(callsTo(fetchFn, '/api/routes/analyze/')).toHaveLength(1);

    const map = instances.at(-1);
    await waitFor(() => expect(map.sources.routes.data.features).toHaveLength(3));
    const uploads = Object.fromEntries(Object.entries(map.sources).map(([k, s]) => [k, s.setDataCount]));

    // Route switching updates cards, map filters and bottom panel - without re-uploading data.
    const other = analysis.routes[1];
    await user.click(screen.getByTestId(`route-card-${other.id}`));
    expect(screen.getByTestId(`route-card-${other.id}`)).toHaveAttribute('aria-pressed', 'true');
    expect(map.filters['segments-line']).toEqual(['==', ['get', 'routeId'], other.id]);
    expect(screen.getByText(new RegExp(`${other.name} · `))).toBeInTheDocument();
    expect(map.sources.routes.setDataCount).toBe(uploads.routes);
    expect(map.sources['weather-points'].setDataCount).toBe(uploads['weather-points']);

    // Slider: paint-only update, no new API requests.
    const before = fetchFn.mock.calls.length;
    fireEvent.change(screen.getByRole('slider', { name: 'Hours after departure' }), { target: { value: '24' } });
    expect(map.paint['heat-risk.circle-color'][1]).toEqual(['get', 'r24']);
    expect(fetchFn.mock.calls.length).toBe(before);
    expect(map.sources['weather-points'].setDataCount).toBe(uploads['weather-points']);

    // Checkpoint click on the map opens the popup with its details.
    act(() => map.fire('click:checkpoints', { features: [{ properties: { routeId: other.id, index: 2 } }] }));
    const details = await screen.findByTestId('checkpoint-details');
    expect(details.textContent).toContain(`${other.name} · Checkpoint 2`);
  });

  it('shows the server error message when the analysis fails', async () => {
    mockFetch({ analyze: () => ({ status: 502, body: { error: { code: 'provider_error', message: 'The OSRM service is unavailable right now. Please retry.', fields: {} } } }) });
    const user = userEvent.setup();
    render(<App />);
    await fillAndSubmit(user);
    expect(await screen.findByText('The OSRM service is unavailable right now. Please retry.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Analyze routes' })).toBeEnabled();
  });

  it('maps server validation errors back to fields', async () => {
    mockFetch({ analyze: () => ({ status: 400, body: { error: { code: 'invalid_input', message: 'x', fields: { departure: 'Departure is in the past.' } } } }) });
    const user = userEvent.setup();
    render(<App />);
    await fillAndSubmit(user);
    expect(await screen.findByText('Departure is in the past.')).toBeInTheDocument();
  });

  it('changing the sampling interval after a result re-analyses with the new interval', async () => {
    const fetchFn = mockFetch();
    const user = userEvent.setup();
    render(<App />);
    await fillAndSubmit(user);
    await screen.findByTestId('recommendation');
    await user.click(screen.getByRole('radio', { name: '50 mi' }));
    await waitFor(() => expect(callsTo(fetchFn, '/api/routes/analyze/')).toHaveLength(2));
    expect(JSON.parse(callsTo(fetchFn, '/api/routes/analyze/')[1][1].body).interval_mi).toBe(50);
  });
});
