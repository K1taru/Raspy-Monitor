import axios from 'axios';

function csrfCookie() {
  const cookie = document.cookie.split('; ').find(
    (entry) => entry.startsWith('__Host-raspy-csrf=') || entry.startsWith('raspy-csrf='),
  );
  return cookie?.split('=')[1];
}

function csrfHeaders(token = csrfCookie()) {
  return { 'X-CSRF-Token': token };
}

function withSessionLock(callback) {
  // Secure contexts on supported browsers share one lock across same-origin tabs.
  return navigator.locks ? navigator.locks.request('raspy-session', callback) : callback();
}

let refreshing;
export function refreshSession() {
  if (!refreshing) {
    refreshing = withSessionLock(async () => {
      const token = csrfCookie();
      if (!token) return false;
      const current = await axios.get('/auth/verify', { skipSessionRetry: true, validateStatus: () => true });
      if (current.status === 200) return true;
      if (!['access_expired', 'access_missing'].includes(current.data?.code)) return false;
      if (!navigator.locks) return false;
      const response = await axios.post('/auth/refresh', {}, {
        headers: csrfHeaders(token), validateStatus: (status) => status === 200 || status === 401,
      });
      return response.status === 200;
    }).finally(() => { refreshing = undefined; });
  }
  return refreshing;
}

axios.interceptors.response.use(undefined, async (error) => {
  const config = error.config;
  const code = error.response?.data?.code;
  if (config?.method === 'get' && !config.skipSessionRetry && !config.url?.startsWith('/auth/login')) {
    if (['access_expired', 'access_missing'].includes(code) && await refreshSession()) {
      return axios.request({ ...config, skipSessionRetry: true });
    }
    if (error.response?.status === 401) window.dispatchEvent(new Event('raspy-signed-out'));
  }
  throw error;
});

export async function protectedPost(url, data = {}) {
  // Check/refresh before the write. A write is never automatically replayed.
  if (!await refreshSession()) {
    window.dispatchEvent(new Event('raspy-signed-out'));
    throw new Error('Sign in again');
  }
  return axios.post(url, data, { headers: csrfHeaders() });
}

export function logout() {
  return withSessionLock(() => axios.post('/auth/logout', {}, { headers: csrfHeaders() }));
}
