import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { callsTo, mockFetch } from '../../test/helpers';
import TripForm from './TripForm';

async function pick(user, label, text, option) {
  const input = screen.getByRole('combobox', { name: label });
  await user.clear(input);
  await user.type(input, text);
  const opt = await screen.findByRole('option', { name: new RegExp(option) }, { timeout: 2000 });
  fireEvent.mouseDown(opt);
}

describe('TripForm', () => {
  let fetchFn;
  beforeEach(() => { fetchFn = mockFetch(); });

  it('shows validation messages and does not submit an empty form', async () => {
    const onSubmit = vi.fn();
    render(<TripForm onSubmit={onSubmit} />);
    await userEvent.click(screen.getByRole('button', { name: 'Analyze routes' }));
    expect(screen.getByText('Enter an origin.')).toBeInTheDocument();
    expect(screen.getByText('Enter a destination.')).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('requires choosing a suggestion so coordinates are known', async () => {
    const onSubmit = vi.fn();
    render(<TripForm onSubmit={onSubmit} />);
    await userEvent.type(screen.getByRole('combobox', { name: 'Origin' }), 'Chicago');
    await userEvent.click(screen.getByRole('button', { name: 'Analyze routes' }));
    expect(screen.getByText('Select the origin from the suggestions.')).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('autocompletes, validates load and submits the API payload', async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<TripForm onSubmit={onSubmit} />);
    await pick(user, 'Origin', 'Chica', 'Chicago');
    await pick(user, 'Destination', 'Denv', 'Denver');
    const load = screen.getByLabelText('Load weight');
    await user.clear(load);
    await user.type(load, '90000');
    await user.click(screen.getByRole('button', { name: 'Analyze routes' }));
    expect(screen.getByText(/cannot exceed 80,000 lb/)).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();

    await user.clear(load);
    await user.type(load, '42000');
    await user.click(screen.getByRole('radio', { name: '10 mi' }));
    await user.click(screen.getByRole('button', { name: 'Analyze routes' }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
    const payload = onSubmit.mock.calls[0][0];
    expect(payload.origin).toEqual({ label: 'Chicago, Illinois, United States', lat: 41.8781, lon: -87.6298 });
    expect(payload.destination.lat).toBe(39.7392);
    expect(payload.load_lb).toBe(42000);
    expect(payload.interval_mi).toBe(10);
    expect(payload.departure_date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });

  it('debounces autocomplete requests', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    render(<TripForm onSubmit={vi.fn()} />);
    const input = screen.getByRole('combobox', { name: 'Origin' });
    fireEvent.focus(input);
    for (const t of ['Ch', 'Chi', 'Chic', 'Chica', 'Chicag']) fireEvent.change(input, { target: { value: t } });
    await act(async () => { vi.advanceTimersByTime(400); });
    await waitFor(() => expect(callsTo(fetchFn, '/api/geocode/autocomplete/')).toHaveLength(1));
    expect(new URL(callsTo(fetchFn, '/api/geocode/autocomplete/')[0][0]).searchParams.get('q')).toBe('Chicag');
    vi.useRealTimers();
  });

  it('disables submit while loading and shows server field errors', () => {
    const { rerender } = render(<TripForm onSubmit={vi.fn()} loading />);
    expect(screen.getByRole('button', { name: /Analyzing routes/ })).toBeDisabled();
    rerender(<TripForm onSubmit={vi.fn()} serverError={{ message: 'x', fields: { departure: 'Departure is in the past.' } }} />);
    expect(screen.getByText('Departure is in the past.')).toBeInTheDocument();
  });
});
