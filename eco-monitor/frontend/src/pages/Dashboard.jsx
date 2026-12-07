import { AlertTriangle, Building2, Gauge, IndianRupee, Users, Zap } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useApi } from '../api.js'
import { Alert, Badge, Card, ErrorBox, Loading, PageHeader, StatCard, inr, num } from '../components/ui.jsx'

export default function Dashboard() {
  const { data: d, loading, error } = useApi('/api/dashboard')
  if (error) return <ErrorBox message={error} />
  if (loading || !d) return <Loading />

  return (
    <>
      <PageHeader title="Dashboard" subtitle="A live summary of consumers, buildings, meters, electricity use, bills and alerts." />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <StatCard icon={Users} label="Total consumers" value={d.consumers} />
        <StatCard icon={Building2} label="Buildings" value={d.buildings} tone="blue" />
        <StatCard icon={Gauge} label="Electricity meters" value={d.meters} hint={`${d.active_meters} active`} />
        <StatCard icon={Zap} label="Electricity consumption" value={`${num(d.consumption.total)} kWh`}
          hint={`Last 30 days: ${num(d.consumption_30d.total)} kWh`} tone="amber" />
        <StatCard icon={IndianRupee} label="Generated bill amount" value={inr(d.bills_total)} hint={`${d.bills_count} bills generated`} />
        <StatCard icon={AlertTriangle} label="Excessive consumption alerts" value={d.alerts.length}
          hint="Latest usage above 150% of the meter's average" tone={d.alerts.length ? 'red' : 'green'} />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <Card title="Daily consumption, last 30 days" subtitle="All buildings combined (kWh)">
          <div className="h-64">
            <ResponsiveContainer>
              <LineChart data={d.trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e3f1e6" />
                <XAxis dataKey="date" tickFormatter={(v) => v.slice(5)} fontSize={12} />
                <YAxis fontSize={12} width={45} />
                <Tooltip formatter={(v) => [`${num(v)} kWh`, 'Consumption']} />
                <Line type="monotone" dataKey="kwh" stroke="#1f8a4c" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title="Consumption by building, last 30 days" subtitle="Total kWh">
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={d.by_building}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e3f1e6" />
                <XAxis dataKey="building" fontSize={11} tickFormatter={(v) => v.split(' ')[0]} />
                <YAxis fontSize={12} width={45} />
                <Tooltip formatter={(v) => [`${num(v)} kWh`, 'Total']} />
                <Bar dataKey="kwh" fill="#1f8a4c" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <Card title="Excessive consumption alerts" subtitle="Raised when the latest daily usage is above 150% of the historical average (at least 3 earlier readings)" className="mt-6">
        {d.alerts.length === 0 ? (
          <Alert type="success">No unusual consumption right now. All meters are within their normal range.</Alert>
        ) : (
          <ul className="space-y-3">
            {d.alerts.map((a) => (
              <li key={a.meter_id}>
                <Alert type="warning" title={`${a.building} (${a.meter_number})`}>
                  Used <b>{num(a.usage)} kWh</b> on {a.date}, which is <Badge tone="red">{a.percent}% of average</Badge> (usual: {num(a.average)} kWh per day).
                </Alert>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  )
}
