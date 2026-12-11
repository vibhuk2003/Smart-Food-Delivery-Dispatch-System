import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import axios from 'axios';
import App from './App';

vi.mock('axios', () => ({
  default: { get: vi.fn(), post: vi.fn(), delete: vi.fn() },
}));

describe('dispatch simulation UI', () => {
  beforeEach(() => {
    vi.mocked(axios.get).mockResolvedValue({ data: [] });
    vi.mocked(axios.post).mockResolvedValue({ data: {} });
  });

  it('shows the map controls and empty state', async () => {
    render(<App />);

    expect(await screen.findByText('Smart Food Delivery Simulation')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '+ Partner' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '+ Normal Order' })).toBeInTheDocument();
    expect(screen.getByText('No partners available')).toBeInTheDocument();
    expect(screen.getByText('No orders yet')).toBeInTheDocument();
  });
});
