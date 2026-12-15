import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { analysis } from '../../test/helpers';
import ForecastSlider from './ForecastSlider';

describe('ForecastSlider', () => {
  it('spans 0-48 h, shows the forecast timestamp and reports hour changes', () => {
    const onHourChange = vi.fn();
    render(<ForecastSlider hours={analysis.heatmap.hours} hour={6} onHourChange={onHourChange} mode="risk"
      onModeChange={vi.fn()} timeZone="America/Chicago" truck={{ arrived: false, mile: 312, risk: 'high' }} routeName="Route C" />);
    const slider = screen.getByRole('slider', { name: 'Hours after departure' });
    expect(slider).toHaveAttribute('min', '0');
    expect(slider).toHaveAttribute('max', '48');
    expect(screen.getByText('Departure +6 h')).toBeInTheDocument();
    expect(screen.getByTestId('slider-time').textContent).toMatch(/CST/);
    expect(screen.getByTestId('slider-truck').textContent).toMatch(/312 mi/);
    fireEvent.change(slider, { target: { value: '30' } });
    expect(onHourChange).toHaveBeenCalledWith(30);
  });

  it('switches overlay mode', () => {
    const onModeChange = vi.fn();
    render(<ForecastSlider hours={analysis.heatmap.hours} hour={0} onHourChange={vi.fn()} mode="risk"
      onModeChange={onModeChange} timeZone="UTC" />);
    fireEvent.click(screen.getByRole('radio', { name: 'Snow' }));
    expect(onModeChange).toHaveBeenCalledWith('snow');
  });
});
