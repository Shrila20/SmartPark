import { useCallback, useEffect, useRef, useState } from 'react';

export const AUTH_EXPIRED = 'smartpark-auth-expired';

async function request(url, options) {
  const res = await fetch(url, { credentials: 'same-origin', ...options });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && !url.startsWith('/api/auth/')) window.dispatchEvent(new Event(AUTH_EXPIRED));
    throw new Error(body.error || `Request failed (${res.status})`);
  }
  return body;
}

const send = (method, body) => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: body === undefined ? undefined : JSON.stringify(body),
});

const qs = (params) => {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => v !== '' && v != null && p.set(k, v));
  return p.toString();
};

export const api = {
  // accounts
  me: () => request('/api/auth/me'),
  login: (email, password) => request('/api/auth/login', send('POST', { email, password })),
  register: (name, email, password) => request('/api/auth/register', send('POST', { name, email, password })),
  logout: () => request('/api/auth/logout', send('POST')),
  updateProfile: (name) => request('/api/auth/profile', send('PUT', { name })),
  changePassword: (current, next) => request('/api/auth/password', send('POST', { current, new: next })),
  users: () => request('/api/users'),
  setRole: (id, role) => request(`/api/users/${id}`, send('PATCH', { role })),
  resetPassword: (id, password) => request(`/api/users/${id}/password`, send('POST', { password })),
  deleteUser: (id) => request(`/api/users/${id}`, send('DELETE')),
  // parking
  status: () => request('/api/status'),
  slots: () => request('/api/slots'),
  saveSlots: (slots) => request('/api/slots', send('PUT', slots)),
  entrance: () => request('/api/entrance'),
  saveEntrance: (point) => request('/api/entrance', send('PUT', { point })),
  captureReference: () => request('/api/reference/capture', send('POST')),
  settings: () => request('/api/settings'),
  saveSettings: (section, values) => request(`/api/settings/${section}`, send('PUT', values)),
  rates: () => request('/api/rates'),
  fee: (minutes) => request(`/api/fee?minutes=${minutes}`),
  history: (params) => request(`/api/history?${qs(params)}`),
  historyCsvUrl: (params) => `/api/history.csv?${qs(params)}`,
  stats: (range) => request(`/api/stats?range=${range}`),
  occupancy: (hours) => request(`/api/occupancy?hours=${hours}`),
  analytics: (range) => request(`/api/analytics?range=${range}`),
  notifications: (limit = 20) => request(`/api/notifications?limit=${limit}`),
  markRead: () => request('/api/notifications/read', send('POST')),
  // paying the parking fee (works without signing in)
  publicLot: () => request('/api/public/lot'),
  publicSession: (eventId) => request(`/api/public/session/${eventId}`),
  startPayment: (eventId) => request('/api/pay/start', send('POST', { event_id: eventId })),
  payment: (id) => request(`/api/pay/${id}`),
  claimPayment: (id, utr) => request(`/api/pay/${id}/claim`, send('POST', { utr })),
  receipt: (no) => request(`/api/receipt/${encodeURIComponent(no)}`),
  // payments (admin)
  payments: () => request('/api/payments'),
  confirmPayment: (id) => request(`/api/payments/${id}/confirm`, send('POST')),
  rejectPayment: (id) => request(`/api/payments/${id}/reject`, send('POST')),
  cashPayment: (eventId) => request(`/api/events/${eventId}/cash`, send('POST')),
};

/** Calls `fn` now and then every `ms` milliseconds. Keeps the last good data if a call fails. */
export function usePoll(fn, ms, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const reload = useCallback(async () => {
    try {
      const data = await fnRef.current();
      setState({ data, error: null, loading: false });
    } catch (error) {
      setState((s) => ({ ...s, error, loading: false }));
    }
  }, []);
  useEffect(() => {
    reload();
    const id = setInterval(reload, ms);
    return () => clearInterval(id);
  }, [ms, reload, ...deps]); // eslint-disable-line react-hooks/exhaustive-deps
  return { ...state, reload };
}
