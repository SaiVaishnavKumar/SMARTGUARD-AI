import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import App from './App';

vi.mock('./services/api', () => ({
  api: {
    get: vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/health')) return Promise.resolve({ data: { status: 'ok' } });
      if (url.includes('/api/equipment')) return Promise.resolve({ data: [] });
      if (url.includes('/api/dashboard/summary')) {
        return Promise.resolve({
          data: {
            kpis: {
              total_equipment: 3,
              healthy_equipment: 2,
              warning_equipment: 1,
              critical_equipment: 0,
              active_alerts: 1,
              sensor_trust_status: 'ACCEPTABLE',
              trust_distribution: { ACCEPTABLE: 3, DEGRADED: 0, UNRELIABLE: 0 },
              total_measurements: 216,
              model_status: '2 Active',
              active_models: [],
            },
            health_distribution: [
              { name: 'Healthy', value: 2 },
              { name: 'Warning', value: 1 },
              { name: 'Critical', value: 0 },
            ],
            selected_equipment_id: 1,
            telemetry_trends: [],
            equipment_overview: [],
            recent_alerts: [],
            recent_anomalies: [],
            sensor_quality_summary: [],
            hardware_phase_status: {
              phase: 'PHASE_I_SOFTWARE_DEMO',
              physical_hardware_connected: false,
              registered_devices: 2,
            },
          },
        });
      }
      return Promise.resolve({ data: [] });
    }),
    post: vi.fn(),
  },
  extractErrorMessage: (e: unknown) => String(e),
}));

describe('SMARTGUARD AI App Shell', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders persistent 13-module sidebar and Phase I banner', async () => {
    render(<App />);
    expect((await screen.findAllByText('SMARTGUARD AI')).length).toBeGreaterThan(0);
    expect(screen.getByText('Sensor Trust Center')).toBeInTheDocument();
    expect(screen.getByText('Fault Injection Lab')).toBeInTheDocument();
    expect(screen.getByText('Maintenance Copilot')).toBeInTheDocument();
    expect(screen.getByText('PHASE I SOFTWARE DEMONSTRATION')).toBeInTheDocument();
  });

  it('opens the mobile navigation and closes it with Escape', async () => {
    render(<App />);
    const menuButton = await screen.findByRole('button', { name: 'Open menu' });
    fireEvent.click(menuButton);
    expect(screen.getByRole('dialog', { name: 'Main navigation' })).toBeInTheDocument();

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'Main navigation' })).not.toBeInTheDocument();
  });
});
