import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { RefreshCw } from 'lucide-react';
import { api } from '../api.js';
import { useStatus } from '../status.jsx';
import CameraPill from '../components/CameraPill.jsx';
import SpaceEditor from '../components/SpaceEditor.jsx';
import { Num, Section, Slider } from '../components/SettingsForm.jsx';
import { money, previewFee } from '../format.js';

const TABS = [['spaces', 'Spaces and entrance'], ['detection', 'Detection sensitivity'], ['rates', 'Parking rates'], ['payment', 'UPI payment'], ['camera', 'Camera']];

function CameraTab({ s }) {
  const { data: st, error } = useStatus();
  const [checked, setChecked] = useState(null);
  const demo = s.mode === 'demo';
  const cam = st?.camera;
  const check = () => setChecked(Date.now());
  return (
    <div className="stack">
      <section className="card">
        <h2>Camera connection</h2>
        <dl className="kv">
          <dt>Status</dt><dd><CameraPill /></dd>
          <dt>Source</dt><dd>{cam?.source || '–'}</dd>
          <dt>Picture</dt><dd className="num">{cam?.resolution ? `${cam.resolution[0]}×${cam.resolution[1]}, ${cam.fps} fps` : '–'}</dd>
          <dt>Last problem</dt><dd>{cam?.error || 'None'}</dd>
        </dl>
        <div className="actions">
          <button className="btn" onClick={check}><RefreshCw size={16} aria-hidden="true" />Check connection</button>
          {checked && (
            <span className={`pill ${!error && cam?.state === 'connected' ? 'ok' : 'bad'}`} role="status">
              {!error && cam?.state === 'connected' ? 'The camera is sending pictures.' : 'No pictures from the camera. Check the cable and the device name below.'}
            </span>
          )}
        </div>
      </section>
      <Section title="Camera source" section="camera" initial={s.camera} saveLabel="Save and reconnect">
        {(v, set) => (
          <>
            {demo && <div className="notice info">Demo mode is on, so these settings are not used.</div>}
            <div className="formgrid">
              <div className="field">
                <label>Source</label>
                <select className="select" value={v.type} onChange={(e) => set('type', e.target.value)}>
                  <option value="usb">USB webcam</option><option value="video">Video file</option><option value="images">Folder of images</option>
                </select>
              </div>
              {v.type === 'usb' && <div className="field"><label>Camera device</label><input className="input" value={v.device} onChange={(e) => set('device', e.target.value)} /><span className="hint">/dev/video0 on the Raspberry Pi, 0 on Windows.</span></div>}
              {v.type === 'video' && <div className="field"><label>Video file path</label><input className="input" value={v.video_path} onChange={(e) => set('video_path', e.target.value)} /><span className="hint">The clip loops, so you can test without a camera.</span></div>}
              {v.type === 'images' && <div className="field"><label>Image folder</label><input className="input" value={v.images_dir} onChange={(e) => set('images_dir', e.target.value)} /><span className="hint">JPG, PNG or BMP files, shown one after another.</span></div>}
              {v.type === 'usb' && (<>
                <Num label="Width (px)" value={v.width} onChange={(x) => set('width', x)} step={80} min={160} max={3840} />
                <Num label="Height (px)" value={v.height} onChange={(x) => set('height', x)} step={60} min={120} max={2160} />
              </>)}
            </div>
            <p className="hint" style={{ marginTop: 10 }}>After changing the camera or its resolution, capture the empty-lot photo again on the Spaces tab.</p>
          </>
        )}
      </Section>
    </div>
  );
}

function PaymentTab({ s }) {
  return (
    <Section title="UPI payment" section="payment" initial={s.payment}>
      {(v, set) => (
        <div className="stack">
          <div className="formgrid">
            <div className="field">
              <label>Your UPI ID (money is sent here)</label>
              <input className="input" placeholder="e.g. yourname@okaxis" value={v.upi_id} onChange={(e) => set('upi_id', e.target.value)} />
              <span className="hint">Find it in GPay / PhonePe / Paytm under your profile. Leave empty to show a DEMO QR.</span>
            </div>
            <div className="field">
              <label>Name shown in the UPI app</label>
              <input className="input" maxLength={60} value={v.payee_name} onChange={(e) => set('payee_name', e.target.value)} />
            </div>
            <Num label="Minutes to leave after paying" hint="Staying longer than this adds the extra time to the fee." value={v.exit_grace_minutes} onChange={(x) => set('exit_grace_minutes', x)} min={0} max={240} />
          </div>
          <fieldset className="radios">
            <legend>When a driver taps “I have paid”</legend>
            <label><input type="radio" checked={v.mode === 'demo'} onChange={() => set('mode', 'demo')} /> <span><strong>Demo mode</strong>: accept at once. Good for presentations; nothing is checked.</span></label>
            <label><input type="radio" checked={v.mode === 'manual'} onChange={() => set('mode', 'manual')} /> <span><strong>Manual check</strong>: the driver enters the UPI transaction ID and you confirm it on the Payments page after seeing the money in your UPI app.</span></label>
          </fieldset>
          <p className="hint">A UPI QR code alone cannot tell the website that money arrived. Fully automatic confirmation needs a payment gateway (for example Razorpay) with a merchant account and internet.</p>
        </div>
      )}
    </Section>
  );
}

export default function ManageParking() {
  const [params] = useSearchParams();
  const [tab, setTab] = useState(TABS.some(([id]) => id === params.get('tab')) ? params.get('tab') : 'spaces');
  const [s, setS] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => { api.settings().then(setS).catch(setError); }, []);

  return (
    <>
      <div className="pagehead"><div><h1>Manage Parking</h1><p className="sub">Administrators only.</p></div></div>
      <div className="tabs" role="tablist">
        {TABS.map(([id, label]) => <button key={id} role="tab" aria-selected={tab === id} onClick={() => setTab(id)}>{label}</button>)}
      </div>
      {tab === 'spaces' && <SpaceEditor />}
      {tab !== 'spaces' && error && <div className="notice bad">Could not load settings: {error.message}</div>}
      {tab !== 'spaces' && !s && !error && <div className="empty">Loading…</div>}
      {s && tab === 'detection' && (
        <Section title="Detection sensitivity" section="detection" initial={s.detection}>
          {(v, set) => (
            <div className="formgrid">
              <Slider label="Occupied above" value={v.on_threshold} min={0.05} max={0.9} step={0.01} onChange={(x) => set('on_threshold', x)} format={(x) => x.toFixed(2)} hint="A space becomes occupied when its score rises above this." />
              <Slider label="Free below" value={v.off_threshold} min={0.02} max={0.8} step={0.01} onChange={(x) => set('off_threshold', x)} format={(x) => x.toFixed(2)} hint="It becomes free again only when the score falls below this. Keep it lower than the value on the left." />
              <Slider label="Wait before changing" value={v.confirm_seconds} min={0} max={15} step={0.5} onChange={(x) => set('confirm_seconds', x)} format={(x) => `${x}s`} hint="Ignores shadows and people walking past." />
              <Slider label="Brightness sensitivity" value={v.lightness_delta} min={8} max={80} step={1} onChange={(x) => set('lightness_delta', x)} hint="Lower finds dark cars on dark ground, but reacts more to shadows." />
              <Slider label="Colour sensitivity" value={v.color_delta} min={4} max={50} step={1} onChange={(x) => set('color_delta', x)} hint="Lower notices cars with a colour close to the ground." />
            </div>
          )}
        </Section>
      )}
      {s && tab === 'rates' && (
        <Section title="Parking rates" section="fees" initial={s.fees}>
          {(v, set) => (
            <>
              <div className="formgrid">
                <div className="field"><label>Currency symbol</label><input className="input" maxLength={4} value={v.currency} onChange={(e) => set('currency', e.target.value)} /></div>
                <Num label="Rate per hour" value={v.rate_per_hour} onChange={(x) => set('rate_per_hour', x)} min={0} />
                <Num label="Billing step (minutes)" hint="Every started step is charged." value={v.unit_minutes} onChange={(x) => set('unit_minutes', x)} min={1} />
                <Num label="Free minutes" hint="No charge for short stays." value={v.grace_minutes} onChange={(x) => set('grace_minutes', x)} min={0} />
                <Num label="Minimum fee" value={v.min_fee} onChange={(x) => set('min_fee', x)} min={0} />
              </div>
              <p className="muted" style={{ marginTop: 12 }}>
                Example: a 50 minute stay costs{' '}
                <strong className="num">{money(previewFee(50, { ...v, rate_per_hour: +v.rate_per_hour, unit_minutes: +v.unit_minutes || 1, grace_minutes: +v.grace_minutes, min_fee: +v.min_fee }), v.currency)}</strong>.
                Fees are fixed when a session ends; running sessions use the latest rates.
              </p>
            </>
          )}
        </Section>
      )}
      {s && tab === 'payment' && <PaymentTab s={s} />}
      {s && tab === 'camera' && <CameraTab s={s} />}
    </>
  );
}
