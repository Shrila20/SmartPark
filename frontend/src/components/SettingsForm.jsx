import { useEffect, useState } from 'react';
import { api } from '../api.js';

/** A settings card that saves one section of the configuration. */
export function Section({ title, section, initial, onSaved, children, saveLabel = 'Save changes' }) {
  const [vals, setVals] = useState(initial);
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => setVals(initial), [initial]);
  const set = (k, v) => setVals((s) => ({ ...s, [k]: v }));
  const save = async () => {
    setBusy(true);
    try {
      const saved = await api.saveSettings(section, vals);
      setMsg({ ok: true, text: 'Saved.' });
      onSaved?.(saved);
    } catch (e) {
      setMsg({ ok: false, text: e.message });
    }
    setBusy(false);
  };
  return (
    <section className="card">
      {title && <h2>{title}</h2>}
      {children(vals, set)}
      <div className="actions">
        <button className="btn primary" onClick={save} disabled={busy}>{saveLabel}</button>
        {msg && <span className={msg.ok ? 'pill ok' : 'pill bad'} role="status">{msg.text}</span>}
      </div>
    </section>
  );
}

export const Num = ({ label, hint, value, onChange, step = 1, min, max }) => (
  <div className="field">
    <label>{label}</label>
    <input className="input num" type="number" value={value} step={step} min={min} max={max} onChange={(e) => onChange(e.target.value)} />
    {hint && <span className="hint">{hint}</span>}
  </div>
);

export const Slider = ({ label, hint, value, onChange, min, max, step, format = (v) => v }) => (
  <div className="field">
    <div className="rangeval"><label>{label}</label><span className="num">{format(Number(value))}</span></div>
    <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} />
    <span className="hint">{hint}</span>
  </div>
);
