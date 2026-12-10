import { describe, expect, it } from 'vitest';
import type { AxiosAdapter } from 'axios';
import { api } from './api';

describe('API response handling', () => {
  it('rejects a Vercel HTML fallback returned for an API request', async () => {
    const htmlAdapter: AxiosAdapter = async (config) => ({
      data: '<!doctype html><html><body>Frontend fallback</body></html>',
      status: 200,
      statusText: 'OK',
      headers: { 'content-type': 'text/html; charset=utf-8' },
      config,
    });

    await expect(api.get('/api/health', { adapter: htmlAdapter })).rejects.toThrow(
      'Set VITE_API_BASE_URL to your deployed backend URL in Vercel',
    );
  });
});
