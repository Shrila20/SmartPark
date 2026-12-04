import { useStatus } from '../status.jsx';

export default function CameraPill() {
  const { data, error } = useStatus();
  if (!data) return <span className={`pill ${error ? 'bad' : ''}`}><i className="dot" />{error ? 'Monitor offline' : 'Connecting…'}</span>;
  const cam = data.camera;
  const stale = !!error;
  const kind = stale ? 'bad' : cam.state === 'connected' ? 'ok' : cam.state === 'connecting' ? 'warn' : 'bad';
  const text = stale ? 'Monitor offline' : cam.state === 'connected' ? 'Camera connected' : cam.state === 'connecting' ? 'Camera connecting…' : 'Camera disconnected';
  return <span className={`pill ${kind}`} title={cam.error || cam.source}><i className="dot" />{text}</span>;
}
