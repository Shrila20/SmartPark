export function duration(seconds) {
  if (seconds == null || Number.isNaN(seconds)) return '–';
  const s = Math.max(0, Math.round(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (h) return `${h}h ${String(m).padStart(2, '0')}m`;
  if (m) return `${m}m ${String(s % 60).padStart(2, '0')}s`;
  return `${s}s`;
}

export const money = (value, currency = '₹') =>
  value == null ? '–' : `${currency}${Number(value).toFixed(2)}`;

export const clock = (ts) =>
  ts ? new Date(ts * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '–';

export const dateTime = (ts) =>
  ts
    ? new Date(ts * 1000).toLocaleString([], {
        day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit',
      })
    : '–';

export const hourLabel = (h) => (h == null ? '–' : `${String(h).padStart(2, '0')}:00`);

/** Same rule as backend/parking/fees.py so the Settings preview matches real charges. */
export function previewFee(minutes, f) {
  if (minutes <= f.grace_minutes) return 0;
  const units = Math.ceil(minutes / f.unit_minutes);
  return Math.max(f.min_fee, (units * f.rate_per_hour * f.unit_minutes) / 60);
}

export const initials = (name = '') =>
  name.split(' ').filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join('') || '?';

export function ago(ts) {
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return dateTime(ts);
}

export const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
