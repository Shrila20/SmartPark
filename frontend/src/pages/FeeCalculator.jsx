import { useEffect, useMemo, useRef, useState } from 'react';
import { api, usePoll } from '../api.js';
import { useStatus } from '../status.jsx';
import { clock, duration, money } from '../format.js';

export default function FeeCalculator() {
  const { data: st } = useStatus();
  const { data: rates } = usePoll(api.rates, 60000);
  const { data: hist } = usePoll(() => api.history({ status: 'completed', page_size: 15 }), 15000);
  const [source, setSource] = useState('custom');
  const [hours, setHours] = useState('2');
  const [mins, setMins] = useState('0');
  const [result, setResult] = useState(null);
  const [problem, setProblem] = useState('');
  const [note, setNote] = useState('');
  const lastMinutes = useRef(0);

  const parked = (st?.slots || []).filter((s) => s.state === 'occupied');
  const minutes = useMemo(() => {
    if (source.startsWith('slot:')) {
      const s = parked.find((x) => x.id === source.slice(5));
      return s ? s.duration_s / 60 : 0;
    }
    if (source.startsWith('event:')) {
      const e = hist?.items?.find((x) => String(x.id) === source.slice(6));
      return e ? e.duration_s / 60 : 0;
    }
    return (Number(hours) || 0) * 60 + (Number(mins) || 0);
  }, [source, hours, mins, st, hist]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { if (source !== 'custom') lastMinutes.current = minutes; }, [source, minutes]);
  // If the chosen car has left (or the session scrolled out of the list), keep its last known time
  useEffect(() => {
    const gone = (source.startsWith('slot:') && st && !parked.some((s) => s.id === source.slice(5)))
      || (source.startsWith('event:') && hist && !hist.items.some((e) => String(e.id) === source.slice(6)));
    if (gone) {
      const m = Math.round(lastMinutes.current);
      setHours(String(Math.floor(m / 60)));
      setMins(String(m % 60));
      setSource('custom');
      setNote('That car has left, so its final time was copied into the manual fields.');
    }
  }, [source, st, hist]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const id = setTimeout(() => {
      api.fee(Math.max(0, Math.round(minutes * 100) / 100)).then((r) => { setResult(r); setProblem(''); }).catch((e) => setProblem(e.message));
    }, 200);
    return () => clearTimeout(id);
  }, [minutes]);

  const cur = result?.currency || rates?.currency || '₹';
  const custom = source === 'custom';

  return (
    <>
      <div className="pagehead"><div><h1>Parking Fee Calculator</h1><p className="sub">Uses the same rates the system charges.</p></div></div>
      <div className="calc">
        <section className="card">
          <h2>Parking duration</h2>
          <div className="stack">
            <div className="field">
              <label htmlFor="src">Select a parking slot or session</label>
              <select id="src" className="select" value={source} onChange={(e) => { setSource(e.target.value); setNote(''); }}>
                <option value="custom">Enter duration manually</option>
                {parked.length > 0 && (
                  <optgroup label="Parked now (live)">
                    {parked.map((s) => <option key={s.id} value={`slot:${s.id}`}>{s.name}: {duration(s.duration_s)} so far</option>)}
                  </optgroup>
                )}
                {hist?.items?.length > 0 && (
                  <optgroup label="Recent sessions">
                    {hist.items.map((e) => <option key={e.id} value={`event:${e.id}`}>{e.slot_name}: {clock(e.entry_ts)} to {clock(e.exit_ts)} ({duration(e.duration_s)})</option>)}
                  </optgroup>
                )}
              </select>
            </div>
            {note && <div className="notice info">{note}</div>}
            {custom ? (
              <div className="formgrid">
                <div className="field"><label htmlFor="h">Hours</label><input id="h" className="input num" type="number" min="0" max="999" value={hours} onChange={(e) => setHours(e.target.value)} /></div>
                <div className="field"><label htmlFor="m">Minutes</label><input id="m" className="input num" type="number" min="0" max="59" value={mins} onChange={(e) => setMins(e.target.value)} /></div>
              </div>
            ) : (
              <p className="muted">Duration: <strong className="num">{duration(minutes * 60)}</strong>{source.startsWith('slot:') ? ' (updates while the car stays)' : ''}</p>
            )}
            {rates && (
              <dl className="kv">
                <dt>Rate per hour</dt><dd className="num">{money(rates.rate_per_hour, rates.currency)}</dd>
                <dt>Billed in steps of</dt><dd className="num">{rates.unit_minutes} min</dd>
                <dt>Free time</dt><dd className="num">{rates.grace_minutes} min</dd>
                <dt>Minimum fee</dt><dd className="num">{money(rates.min_fee, rates.currency)}</dd>
              </dl>
            )}
          </div>
        </section>
        <section className="card" aria-live="polite">
          <h2>Total Parking Fee</h2>
          {problem ? <div className="notice bad">{problem}</div> : (
            <div className="result">
              <div className="muted">Parking duration: <strong className="num">{duration(minutes * 60)}</strong></div>
              <div className="big num">{money(result?.amount, cur)}</div>
            </div>
          )}
          {result && (
            <div className="rows">
              <div><span>Duration</span><strong className="num">{duration(result.minutes * 60)}</strong></div>
              <div><span>Billing steps</span><strong className="num">{result.free ? 'None (inside free time)' : `${result.units} × ${result.unit_minutes} min`}</strong></div>
              <div><span>Billed time</span><strong className="num">{result.billed_minutes} min</strong></div>
            </div>
          )}
        </section>
      </div>
    </>
  );
}
