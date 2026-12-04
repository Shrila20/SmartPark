import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Camera, Copy, DoorOpen, RefreshCw, Save, SquarePlus, Trash2 } from 'lucide-react';
import { api } from '../api.js';
import { useStatus } from '../status.jsx';

const clamp = (v) => Math.min(1, Math.max(0, v));
const newId = () => 's' + Math.random().toString(36).slice(2, 9);
const COLORS = { occupied: '#f0705e', vacant: '#4cc27c', unknown: '#aab4be' };
const rect = ([x0, y0], [x1, y1]) => {
  const l = Math.min(x0, x1), r = Math.max(x0, x1), t = Math.min(y0, y1), b = Math.max(y0, y1);
  return [[l, t], [r, t], [r, b], [l, b]];
};

export default function SpaceEditor() {
  const { data: st } = useStatus();
  const [slots, setSlots] = useState([]);
  const [entrance, setEntrance] = useState(null);
  const [saved, setSaved] = useState('');
  const [sel, setSel] = useState(null);
  const [mode, setMode] = useState('select'); // select | draw | entrance
  const [drag, setDrag] = useState(null);
  const [nat, setNat] = useState([960, 540]);
  const [imgKey, setImgKey] = useState(Date.now());
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const svgRef = useRef(null);

  useEffect(() => {
    Promise.all([api.slots(), api.entrance()])
      .then(([s, e]) => { setSlots(s); setEntrance(e.point); setSaved(JSON.stringify([s, e.point])); })
      .catch((e) => setMsg({ ok: false, text: e.message }));
  }, []);

  const dirty = saved !== '' && JSON.stringify([slots, entrance]) !== saved;
  const live = useMemo(() => Object.fromEntries((st?.slots || []).map((s) => [s.id, s])), [st]);
  const [W, H] = nat;

  const toNorm = (e) => {
    const r = svgRef.current.getBoundingClientRect();
    return [clamp((e.clientX - r.left) / r.width), clamp((e.clientY - r.top) / r.height)];
  };
  const setPoints = (id, fn) => setSlots((all) => all.map((s) => (s.id === id ? { ...s, points: fn(s.points) } : s)));
  const nextName = () => {
    const used = new Set(slots.map((s) => s.name.toLowerCase()));
    let n = slots.length + 1;
    while (used.has(`p${n}`)) n++;
    return `P${n}`;
  };
  const remove = useCallback((id) => { setSlots((all) => all.filter((s) => s.id !== id)); setSel(null); }, []);

  useEffect(() => {
    const onKey = (e) => {
      if (!sel || ['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return;
      if (e.key === 'Delete' || e.key === 'Backspace') remove(sel);
      if (e.key === 'Escape') setSel(null);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [sel, remove]);

  const duplicate = () => {
    const s = slots.find((x) => x.id === sel);
    if (!s) return;
    const xs = s.points.map((p) => p[0]), ys = s.points.map((p) => p[1]);
    const w = Math.max(...xs) - Math.min(...xs), h = Math.max(...ys) - Math.min(...ys);
    let dx = w + 0.01, dy = 0;
    if (Math.max(...xs) + dx > 1) { dx = 0; dy = h + 0.01; }
    if (Math.max(...ys) + dy > 1) { dx = 0.02; dy = 0.02; }
    const copy = { id: newId(), name: nextName(), points: s.points.map(([x, y]) => [clamp(x + dx), clamp(y + dy)]) };
    setSlots([...slots, copy]);
    setSel(copy.id);
  };

  const down = (e) => {
    if (mode === 'draw') {
      svgRef.current.setPointerCapture(e.pointerId);
      const p = toNorm(e);
      setDrag({ type: 'draw', start: p, cur: p });
    } else if (mode === 'entrance') {
      setEntrance(toNorm(e));
      setMode('select');
    } else setSel(null);
  };
  const downPoly = (e, s) => {
    if (mode !== 'select') return;
    e.stopPropagation();
    setSel(s.id);
    svgRef.current.setPointerCapture(e.pointerId);
    setDrag({ type: 'move', id: s.id, start: toNorm(e), orig: s.points });
  };
  const downCorner = (e, s, idx) => {
    e.stopPropagation();
    svgRef.current.setPointerCapture(e.pointerId);
    setDrag({ type: 'corner', id: s.id, idx });
  };
  const downEntrance = (e) => {
    e.stopPropagation();
    svgRef.current.setPointerCapture(e.pointerId);
    setDrag({ type: 'entrance' });
  };
  const move = (e) => {
    if (!drag) return;
    const p = toNorm(e);
    if (drag.type === 'draw') setDrag({ ...drag, cur: p });
    else if (drag.type === 'entrance') setEntrance(p);
    else if (drag.type === 'corner') setPoints(drag.id, (pts) => pts.map((q, i) => (i === drag.idx ? p : q)));
    else if (drag.type === 'move') {
      const xs = drag.orig.map((q) => q[0]), ys = drag.orig.map((q) => q[1]);
      const dx = Math.min(1 - Math.max(...xs), Math.max(-Math.min(...xs), p[0] - drag.start[0]));
      const dy = Math.min(1 - Math.max(...ys), Math.max(-Math.min(...ys), p[1] - drag.start[1]));
      setPoints(drag.id, () => drag.orig.map(([x, y]) => [x + dx, y + dy]));
    }
  };
  const up = () => {
    if (drag?.type === 'draw') {
      const [a, b] = [drag.start, drag.cur];
      if (Math.abs(a[0] - b[0]) > 0.015 && Math.abs(a[1] - b[1]) > 0.02) {
        const s = { id: newId(), name: nextName(), points: rect(a, b) };
        setSlots((all) => [...all, s]);
        setSel(s.id);
        setMode('select');
      }
    }
    setDrag(null);
  };

  const save = async () => {
    setBusy(true);
    try {
      const out = await api.saveSlots(slots);
      const ent = await api.saveEntrance(entrance);
      setSlots(out); setEntrance(ent.point); setSaved(JSON.stringify([out, ent.point]));
      setMsg({ ok: true, text: `Saved ${out.length} space${out.length === 1 ? '' : 's'}${ent.point ? ' and the entrance' : ''}.` });
    } catch (e) { setMsg({ ok: false, text: e.message }); }
    setBusy(false);
  };
  const capture = async () => {
    if (!window.confirm('Remove every car from the lot first. Capture the empty-lot photo now?')) return;
    setBusy(true);
    try {
      await api.captureReference();
      setMsg({ ok: true, text: 'Empty-lot photo captured. Cars you place now will be detected.' });
    } catch (e) { setMsg({ ok: false, text: e.message }); }
    setBusy(false);
  };

  const px = (pts) => pts.map(([x, y]) => `${x * W},${y * H}`).join(' ');
  const hr = W * 0.009;
  const modeClass = mode === 'draw' ? 'draw' : mode === 'entrance' ? 'entr' : '';

  return (
    <>
      {msg && <div className={`notice ${msg.ok ? 'good' : 'bad'}`} role="status">{msg.text}</div>}
      <div className="editor">
        <div>
          <div className="toolbar">
            <button className={`btn ${mode === 'draw' ? 'on' : ''}`} onClick={() => setMode(mode === 'draw' ? 'select' : 'draw')}>
              <SquarePlus size={16} aria-hidden="true" />{mode === 'draw' ? 'Drag on the image…' : 'Add parking space'}
            </button>
            <button className="btn" onClick={duplicate} disabled={!sel}><Copy size={16} aria-hidden="true" />Duplicate</button>
            <button className="btn danger" onClick={() => sel && remove(sel)} disabled={!sel}><Trash2 size={16} aria-hidden="true" />Delete</button>
            <button className={`btn ${mode === 'entrance' ? 'on' : ''}`} onClick={() => setMode(mode === 'entrance' ? 'select' : 'entrance')}>
              <DoorOpen size={16} aria-hidden="true" />{mode === 'entrance' ? 'Click the entrance…' : entrance ? 'Move entrance' : 'Mark entrance'}
            </button>
            <button className="btn" onClick={() => setImgKey(Date.now())}><RefreshCw size={16} aria-hidden="true" />New camera image</button>
          </div>
          <div className={`canvas ${modeClass}`}>
            <img src={`/api/snapshot.jpg?t=${imgKey}`} alt="Camera view used to place parking spaces"
                 onLoad={(e) => setNat([e.target.naturalWidth || 960, e.target.naturalHeight || 540])} />
            <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}>
              {slots.map((s) => {
                const state = live[s.id]?.state || 'unknown';
                const on = s.id === sel;
                const top = s.points.reduce((a, p) => (p[1] < a[1] ? p : a), s.points[0]);
                return (
                  <g key={s.id}>
                    <polygon points={px(s.points)} fill={COLORS[state]} fillOpacity={on ? 0.32 : 0.2}
                             stroke={on ? '#ffffff' : COLORS[state]} strokeWidth={on ? W * 0.004 : W * 0.003}
                             style={{ cursor: mode === 'select' ? 'move' : 'crosshair' }} onPointerDown={(e) => downPoly(e, s)} />
                    <text x={top[0] * W + W * 0.006} y={top[1] * H + W * 0.022} fontSize={W * 0.021} fontWeight="600"
                          fill="#fff" stroke="#000" strokeWidth={W * 0.004} paintOrder="stroke" pointerEvents="none">{s.name}</text>
                    {on && s.points.map(([x, y], i) => (
                      <circle key={i} cx={x * W} cy={y * H} r={hr} fill="#fff" stroke="#1a56c4" strokeWidth={W * 0.003}
                              style={{ cursor: 'grab' }} onPointerDown={(e) => downCorner(e, s, i)} />
                    ))}
                  </g>
                );
              })}
              {entrance && (
                <g transform={`translate(${entrance[0] * W}, ${entrance[1] * H})`} style={{ cursor: 'grab' }} onPointerDown={downEntrance}>
                  <circle r={W * 0.014} fill="#2166dd" stroke="#fff" strokeWidth={W * 0.004} />
                  <text y={entrance[1] > 0.9 ? -W * 0.026 : W * 0.04} textAnchor="middle" fontSize={W * 0.018} fontWeight="600" fill="#fff" stroke="#000"
                        strokeWidth={W * 0.004} paintOrder="stroke" pointerEvents="none">ENTRANCE</text>
                </g>
              )}
              {drag?.type === 'draw' && (
                <polygon points={px(rect(drag.start, drag.cur))} fill="#2166dd" fillOpacity="0.25" stroke="#fff"
                         strokeWidth={W * 0.003} strokeDasharray={`${W * 0.01} ${W * 0.006}`} />
              )}
            </svg>
          </div>
          <p className="hint" style={{ marginTop: 8 }}>
            Drag over each space to add it, then drag the white corner dots to match angled spaces. Mark the entrance so “Find Parking” can pick the nearest free space. Keep the camera fixed after capturing the empty-lot photo.
          </p>
        </div>

        <aside className="stack">
          <section className="card">
            <h2>Parking spaces ({slots.length})</h2>
            {slots.length === 0 && <div className="empty">Press “Add parking space” and drag over the first space.</div>}
            <div className="slotlist">
              {slots.map((s) => (
                <div key={s.id} className={`slotrow ${s.id === sel ? 'sel' : ''}`} onClick={() => setSel(s.id)}>
                  <input className="input" value={s.name} maxLength={20} aria-label="Space name"
                         onChange={(e) => setSlots((all) => all.map((x) => (x.id === s.id ? { ...x, name: e.target.value } : x)))} />
                  <button className="btn small danger" aria-label={`Delete ${s.name}`} onClick={(e) => { e.stopPropagation(); remove(s.id); }}><Trash2 size={14} aria-hidden="true" /></button>
                  <span className="score num">
                    {live[s.id]?.score != null ? `score ${live[s.id].score.toFixed(2)} · ${live[s.id].state === 'occupied' ? 'occupied' : live[s.id].state === 'vacant' ? 'free' : 'checking'}` : 'not measured yet'}
                  </span>
                </div>
              ))}
            </div>
            <div className="actions">
              <button className="btn primary" onClick={save} disabled={busy || !dirty}><Save size={16} aria-hidden="true" />Save changes</button>
              {dirty && <span className="pill warn">Unsaved changes</span>}
            </div>
          </section>
          <section className="card">
            <h2>Empty-lot photo</h2>
            <p className="muted" style={{ marginBottom: 10 }}>
              {st?.reference?.captured ? 'A photo is saved.' : 'No photo yet.'} Take every car out, then capture. Detection compares each space with this photo, so capture it again if the camera or the light changes.
            </p>
            <button className="btn primary" onClick={capture} disabled={busy || dirty}><Camera size={16} aria-hidden="true" />Capture empty lot now</button>
            {dirty && <p className="hint" style={{ marginTop: 8 }}>Save your changes first.</p>}
          </section>
          <section className="card">
            <h2>Check detection</h2>
            <p className="muted">With a car in a space its score should be above <strong className="num">{st?.thresholds?.on_threshold ?? 0.28}</strong>, and below <strong className="num">{st?.thresholds?.off_threshold ?? 0.16}</strong> without one. Adjust the limits on the Detection tab.</p>
          </section>
        </aside>
      </div>
    </>
  );
}
