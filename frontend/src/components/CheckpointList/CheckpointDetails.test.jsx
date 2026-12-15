import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { analysis } from '../../test/helpers';
import CheckpointDetails from './CheckpointDetails';

describe('Checkpoint popup content', () => {
  it('shows distance, ETA, wind, rain, snow, weather risk and load-adjusted risk', () => {
    const route = analysis.routes.find((r) => r.checkpoints.some((c) => c.risk.load_adjusted && c.risk.adjusted_risk !== 'unknown'));
    const cp = route.checkpoints.find((c) => c.risk.load_adjusted && c.risk.adjusted_risk !== 'unknown');
    render(<CheckpointDetails route={route} checkpoint={cp} tripTimeZone="America/Chicago" />);
    expect(screen.getByText(`${cp.distance_mi.toLocaleString('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} mi from origin`)).toBeInTheDocument();
    for (const label of ['Est. arrival', 'Wind', 'Rain', 'Snow', 'Weather risk', 'Load-adjusted']) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
    expect(screen.getByText(`${Math.round(cp.weather.wind_mph)} mph`)).toBeInTheDocument();
    expect(screen.getByText(/load rule/)).toBeInTheDocument();
    expect(screen.getByText(cp.risk.load_rule_description)).toBeInTheDocument();
  });

  it('marks missing forecasts as unknown, not safe', () => {
    const route = analysis.routes[0];
    const cp = { ...route.checkpoints[1], weather: { ...route.checkpoints[1].weather, wind_mph: null, status: 'beyond_forecast_horizon' },
      risk: { ...route.checkpoints[1].risk, adjusted_risk: 'unknown', weather_risk: 'unknown' } };
    render(<CheckpointDetails route={route} checkpoint={cp} tripTimeZone="UTC" />);
    expect(screen.getByText(/Beyond forecast horizon: risk treated as unknown, not safe/)).toBeInTheDocument();
    expect(screen.getAllByText('Unknown').length).toBeGreaterThan(0);
  });
});
