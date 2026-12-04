const FILL = { vacant: '#3fbf7a', occupied: '#e5604f', unknown: '#8a96a8' };

const centre = (pts) => [pts.reduce((a, p) => a + p[0], 0) / pts.length, pts.reduce((a, p) => a + p[1], 0) / pts.length];

/** Plain top-view map of the lot drawn from the saved space shapes. */
export default function ParkingMap({ slots, entrance, nearestId, aspect = 16 / 9 }) {
  const W = 1000;
  const H = Math.round(W / aspect);
  const poly = (pts) => pts.map(([x, y]) => `${x * W},${y * H}`).join(' ');
  const near = slots.find((s) => s.id === nearestId);
  const fs = H * 0.055;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Parking layout. Free spaces are green, occupied spaces are red, the nearest free space is outlined in yellow.">
      <rect width={W} height={H} fill="#1c2536" />
      {slots.map((s) => {
        const [cx, cy] = centre(s.points);
        const isNear = s.id === nearestId;
        return (
          <g key={s.id}>
            <polygon points={poly(s.points)} fill={FILL[s.state]} fillOpacity={s.state === 'unknown' ? 0.25 : 0.42}
                     stroke={isNear ? '#ffd24a' : '#f4f6f9'} strokeWidth={isNear ? 7 : 2.5} strokeLinejoin="round" />
            <text x={cx * W} y={cy * H + fs * 0.1} textAnchor="middle" fontSize={fs} fontWeight="600" fill="#fff"
                  fontFamily="Barlow Condensed, sans-serif">{s.name}</text>
            <text x={cx * W} y={cy * H + fs * 1.15} textAnchor="middle" fontSize={fs * 0.5} fill="#fff" fillOpacity="0.85"
                  fontFamily="IBM Plex Sans, sans-serif">{s.state === 'vacant' ? 'Free' : s.state === 'occupied' ? 'Occupied' : '…'}</text>
          </g>
        );
      })}
      {entrance && near && (
        <line x1={entrance[0] * W} y1={entrance[1] * H} x2={centre(near.points)[0] * W} y2={centre(near.points)[1] * H}
              stroke="#ffd24a" strokeWidth="5" strokeDasharray="14 10" strokeLinecap="round" />
      )}
      {entrance && (
        <g transform={`translate(${entrance[0] * W}, ${entrance[1] * H})`}>
          <circle r={H * 0.032} fill="#2166dd" stroke="#fff" strokeWidth="4" />
          <text y={entrance[1] > 0.85 ? -H * 0.05 : H * 0.075} textAnchor="middle" fontSize={fs * 0.62} fontWeight="600" fill="#fff"
                stroke="#1c2536" strokeWidth="4" paintOrder="stroke" fontFamily="IBM Plex Sans, sans-serif">ENTRANCE</text>
        </g>
      )}
    </svg>
  );
}
