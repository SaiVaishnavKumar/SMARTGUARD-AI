import axios from 'axios';

const baseURL = import.meta.env.VITE_API_BASE_URL || '';

export const api = axios.create({
  baseURL,
  timeout: 30000,
});

api.interceptors.response.use((response) => {
  const isApiRequest = response.config.url?.includes('/api/');
  const contentType = response.headers['content-type'];
  const isHtmlResponse =
    (typeof contentType === 'string' && contentType.includes('text/html')) ||
    (typeof response.data === 'string' && /^\s*<!doctype html/i.test(response.data));

  if (isApiRequest && isHtmlResponse) {
    return Promise.reject(
      new Error(
        'The API returned the website page instead of data. Set VITE_API_BASE_URL to your deployed backend URL in Vercel, then redeploy.',
      ),
    );
  }
  return response;
});

api.interceptors.request.use((config) => {
  const token =
    typeof globalThis.localStorage !== 'undefined'
      ? globalThis.localStorage.getItem('smartguard_token')
      : null;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export function extractErrorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const detail = err.response?.data?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) return detail.map((d) => d.msg || JSON.stringify(d)).join('; ');
    return err.message || 'Request failed';
  }
  if (err instanceof Error) return err.message;
  return 'Unexpected error occurred';
}
