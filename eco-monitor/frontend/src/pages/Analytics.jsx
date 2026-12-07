import { useState } from 'react'
import { AlertTriangle, ArrowDown, ArrowUp, Sigma, TrendingUp } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { qs, useApi } from '../api.js'
import { Alert, Badge, COLORS, Card, ErrorBox, Loading, PageHeader, StatCard, Table, inputCls, num } from '../components/ui.jsx'

export default function Analytics() {
  const [days, setDays] = useState(30)
  const [building, setBuilding] = useState('')
  const buildings = useApi('/api/buildings')
  const { data: d, loading, error } = useApi(`/api/analytics${qs({ days, building_id: building })}`)
  if (error) return <ErrorBox message={error} />
  if (!d) return <Loading />

  const names = d.buildings.filter((n) => d.trend.some((r) => n in r))
  const label = days > 0 ? `last ${days} days` : 'all recorded days'

  return (
    <>
      <PageHeader title="Analytics" subtitle="Compare buildings and reporting periods. Pandas groups the data and NumPy calculates the statistics.">
        <select className={`${inputCls} !w-auto`} value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Period">
          {[7, 14, 30, 60].map((n) => <option key={n} value={n}>Last {n} days</option>)}
          <option value={0}>All data</option>
        </select>
        <select className={`${inputCls} !w-auto`} value={building} onChange={(e) => setBuilding(e.target.value)} aria-label="Building">
          <option value="">All buildings</option>
          {(buildings.data || []).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
        </select>
      </PageHeader>

      <div className={`grid gap-4 sm:grid-cols-2 2xl:grid-cols-4 ${loading ? 'opacity-60' : ''}`}>
        <StatCard icon={Sigma} label="Total (np.sum)" value={`${num(d.stats.total)} kWh`} hint={label} />
        <StatCard icon={TrendingUp} label="Average (np.mean)" value={`${num(d.stats.average)} kWh`} tone="blue" hint="per reading" />
        <StatCard icon={ArrowUp} label="Maximum (np.max)" value={`${num(d.stats.maximum)} kWh`} tone="amber" />
        <StatCard icon={ArrowDown} label="Minimum (np.min)" value={`${num(d.stats.minimum)} kWh`} />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <Card title="Daily consumption trend" subtitle={`kWh per day, ${label}`}>
          <div className="h-72">
            <ResponsiveContainer>
              <LineChart data={d.trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e3f1e6" />
                <XAxis dataKey="day" tickFormatter={(v) => v.slice(5)} fontSize={12} />
                <YAxis fontSize={12} width={45} />
                <Tooltip formatter={(v) => `${num(v)} kWh`} />
                <Legend />
                {names.map((n, i) => <Line key={n} type="monotone" dataKey={n} stroke={COLORS[i % COLORS.length]} strokeWidth={2} dot={false} />)}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title="Building comparison" subtitle={`Total kWh, ${label}`}>
          <div className="h-72">
            <ResponsiveContainer>
              <BarChart data={d.by_building}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e3f1e6" />
                <XAxis dataKey="building" fontSize={11} tickFormatter={(v) => v.split(' ')[0]} />
                <YAxis fontSize={12} width={45} />
                <Tooltip formatter={(v) => `${num(v)} kWh`} />
                <Bar dataKey="total_kwh" name="Total kWh" fill="#1f8a4c" radius={[3, 3, 0, 0]} />
                <Bar dataKey="average_kwh" name="Average per day" fill="#0e7490" radius={[3, 3, 0, 0]} />
                <Legend />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <Card title="Monthly comparison" subtitle="Total kWh per month for each building (all recorded data)" className="mt-6">
        <div className="h-72">
          <ResponsiveContainer>
            <BarChart data={d.monthly}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e3f1e6" />
              <XAxis dataKey="month" fontSize={12} />
              <YAxis fontSize={12} width={50} />
              <Tooltip formatter={(v) => `${num(v)} kWh`} />
              <Legend />
              {d.buildings.map((n, i) => <Bar key={n} dataKey={n} fill={COLORS[i % COLORS.length]} radius={[2, 2, 0, 0]} />)}
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <div className="mt-6 grid gap-6 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Card title="Building statistics" subtitle={label}>
          <Table rows={d.by_building} columns={[
            { key: 'building', label: 'Building' },
            { key: 'type', label: 'Type', render: (r) => <Badge tone={r.type === 'Residential' ? 'green' : 'blue'}>{r.type}</Badge> },
            { key: 'total_kwh', label: 'Total', right: true, render: (r) => num(r.total_kwh) },
            { key: 'average_kwh', label: 'Average', right: true, render: (r) => num(r.average_kwh) },
            { key: 'max_kwh', label: 'Max', right: true, render: (r) => num(r.max_kwh) },
            { key: 'min_kwh', label: 'Min', right: true, render: (r) => num(r.min_kwh) },
            { key: 'share_pct', label: 'Share', right: true, render: (r) => `${r.share_pct}%` },
          ]} />
        </Card>
        <Card title="Unusual consumption" subtitle={`Latest usage above ${d.threshold_pct}% of the average, with at least ${d.min_history} earlier readings`}>
          {d.alerts.length === 0 ? <Alert type="success">No unusual consumption detected.</Alert> : (
            <ul className="space-y-3">
              {d.alerts.map((a) => (
                <li key={a.meter_id}>
                  <Alert type="warning" title={a.building}>
                    {num(a.usage)} kWh on {a.date} ({a.percent}% of the {num(a.average)} kWh average)
                  </Alert>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  )
}
