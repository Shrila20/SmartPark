import { useState } from 'react';
import { Bar, BarChart, CartesianGrid, Cell, Area, AreaChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, usePoll } from '../api.js';
import { WEEKDAYS, duration, hourLabel, money } from '../format.js';

const tip = { background: '#fff', border: '1px solid #dce4f0', borderRadius: 8 };
const axis = { stroke: '#53627a', tick: { fontSize: 12 } };

function Chart({ title, children, height = 220, empty }) {
  return (
    <section className="card">
      <h2>{title}</h2>
      <div className="chart" style={{ height }}>
        {empty ? <div className="empty">Not enough data yet. This fills in as cars come and go.</div> : <ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer>}
      </div>
    </section>
  );
}

export default function Analytics() {
  const [range, setRange] = useState('7d');
  const { data, error } = usePoll(() => api.analytics(range), 10000, [range]);
  if (!data) return <div className="empty">{error ? `Could not load analytics: ${error.message}` : 'Loading…'}</div>;

  const cur = data.currency;
  const s = data.stats;
  const daily = data.daily.map((d) => ({ ...d, label: d.day.slice(5) }));
  const week = data.by_weekday.map((v, i) => ({ day: WEEKDAYS[i], pct: v ?? 0, has: v != null }));
  const hours = data.by_hour.map((v, h) => ({ h, pct: v ?? 0 }));
  const donut = [{ name: 'Available', value: data.now.available, color: '#3fbf7a' }, { name: 'Occupied', value: data.now.occupied, color: '#e5604f' }];

  return (
    <>
      <div className="pagehead">
        <div><h1>Analytics</h1><p className="sub">Usage, occupancy and estimated revenue.</p></div>
        <select className="select" value={range} onChange={(e) => setRange(e.target.value)} aria-label="Time range">
          <option value="today">Today</option><option value="7d">Last 7 days</option><option value="30d">Last 30 days</option><option value="all">All time</option>
        </select>
      </div>
      <div className="statrow">
        <div className="tile"><div className="v num">{s.sessions}</div><div className="l">Total parking sessions</div></div>
        <div className="tile"><div className="v num">{money(s.revenue, cur)}</div><div className="l">Estimated parking revenue</div></div>
        <div className="tile"><div className="v num">{duration(s.avg_duration_s)}</div><div className="l">Average stay</div></div>
        <div className="tile"><div className="v num">{data.peak_hour != null ? hourLabel(data.peak_hour) : '–'}</div><div className="l">Most occupied time{data.peak_pct != null ? ` (${Math.round(data.peak_pct)}% full)` : ''}</div></div>
      </div>
      <div className="grid2">
        <Chart title="Daily parking usage" empty={!s.sessions}>
          <BarChart data={daily} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
            <CartesianGrid stroke="#dce4f0" vertical={false} />
            <XAxis dataKey="label" {...axis} minTickGap={16} /><YAxis allowDecimals={false} {...axis} />
            <Tooltip formatter={(v) => [v, 'Sessions']} labelFormatter={(l) => `Day ${l}`} contentStyle={tip} cursor={{ fill: '#eef4ff' }} />
            <Bar dataKey="sessions" fill="#1a56c4" radius={[4, 4, 0, 0]} isAnimationActive={false} />
          </BarChart>
        </Chart>
        <Chart title="Available versus occupied now" empty={!data.now.total}>
          <PieChart>
            <Pie data={donut} dataKey="value" nameKey="name" innerRadius="58%" outerRadius="85%" paddingAngle={2} isAnimationActive={false} label={({ name, value }) => `${name} ${value}`}>
              {donut.map((d) => <Cell key={d.name} fill={d.color} />)}
            </Pie>
            <Tooltip contentStyle={tip} />
          </PieChart>
        </Chart>
      </div>
      <div className="grid2">
        <Chart title="Weekly occupancy (average % full)" empty={!week.some((w) => w.has)}>
          <BarChart data={week} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
            <CartesianGrid stroke="#dce4f0" vertical={false} />
            <XAxis dataKey="day" {...axis} /><YAxis domain={[0, 100]} unit="%" {...axis} />
            <Tooltip formatter={(v) => [`${v}%`, 'Occupied']} contentStyle={tip} cursor={{ fill: '#eef4ff' }} />
            <Bar dataKey="pct" fill="#2166dd" radius={[4, 4, 0, 0]} isAnimationActive={false} />
          </BarChart>
        </Chart>
        <Chart title={`Estimated revenue per day (${cur})`} empty={!s.sessions}>
          <BarChart data={daily} margin={{ top: 6, right: 8, left: -10, bottom: 0 }}>
            <CartesianGrid stroke="#dce4f0" vertical={false} />
            <XAxis dataKey="label" {...axis} minTickGap={16} /><YAxis {...axis} />
            <Tooltip formatter={(v) => [money(v, cur), 'Revenue']} labelFormatter={(l) => `Day ${l}`} contentStyle={tip} cursor={{ fill: '#eef4ff' }} />
            <Bar dataKey="revenue" fill="#13874a" radius={[4, 4, 0, 0]} isAnimationActive={false} />
          </BarChart>
        </Chart>
      </div>
      <Chart title="Occupancy by hour of the day (average % full)" height={200} empty={!data.by_hour.some((v) => v != null)}>
        <AreaChart data={hours} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid stroke="#dce4f0" vertical={false} />
          <XAxis dataKey="h" tickFormatter={(h) => String(h).padStart(2, '0')} {...axis} interval={1} /><YAxis domain={[0, 100]} unit="%" {...axis} />
          <Tooltip labelFormatter={hourLabel} formatter={(v) => [`${v}%`, 'Occupied']} contentStyle={tip} />
          <Area type="monotone" dataKey="pct" stroke="#1a56c4" strokeWidth={2} fill="#1a56c4" fillOpacity={0.15} isAnimationActive={false} />
        </AreaChart>
      </Chart>
    </>
  );
}
