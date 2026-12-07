import { useState } from 'react'
import { FileBarChart, Leaf, Receipt } from 'lucide-react'
import { useApi } from '../api.js'
import { Card, DownloadButton, ErrorBox, Loading, inputCls, inr, num } from '../components/ui.jsx'

function ReportCard({ icon: Icon, title, description, facts, children, base }) {
  return (
    <Card className="flex flex-col">
      <div className="mb-3 flex items-center gap-3">
        <div className="rounded-md bg-leaf-100 p-2.5 text-leaf-700"><Icon size={22} /></div>
        <h3 className="font-semibold text-forest-900">{title}</h3>
      </div>
      <p className="text-sm text-slate-600">{description}</p>
      <ul className="my-4 space-y-1 text-sm text-slate-800">{facts.map((f) => <li key={f}>{f}</li>)}</ul>
      <div className="mt-auto space-y-3">
        {children}
        <div className="flex gap-2">
          <DownloadButton href={`${base}format=pdf`} variant="primary">PDF</DownloadButton>
          <DownloadButton href={`${base}format=csv`}>CSV</DownloadButton>
        </div>
      </div>
    </Card>
  )
}

export default function Reports() {
  const { data: o, error } = useApi('/api/reports/overview')
  const [period, setPeriod] = useState('monthly')
  if (error) return <ErrorBox message={error} />
  if (!o) return <Loading />
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <ReportCard icon={Receipt} title="Electricity bills report" base="/api/reports/bills?"
        description="Every generated bill with consumer, meter, billing period, units, tariff rate and amount."
        facts={[`${o.bills.count} bills`, `Total billed: ${inr(o.bills.total)}`]} />
      <ReportCard icon={FileBarChart} title="Consumption summary report" base={`/api/reports/consumption?period=${period}&`}
        description="Consumption per building with total, average, maximum and minimum for the chosen period."
        facts={[`${o.consumption.count} daily readings`, o.consumption.first ? `${o.consumption.first} to ${o.consumption.last}` : 'No readings yet']}>
        <select className={inputCls} value={period} onChange={(e) => setPeriod(e.target.value)} aria-label="Report period">
          <option value="daily">Daily</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option>
        </select>
      </ReportCard>
      <ReportCard icon={Leaf} title="Environmental sustainability report" base="/api/reports/sustainability?"
        description="Monthly and per-building consumption, renewable electricity, estimated carbon emissions and renewable share."
        facts={[`${o.sustainability.count} saved monthly records`, o.sustainability.latest ? `Latest saved month: ${o.sustainability.latest}` : 'No monthly record saved yet']} />
    </div>
  )
}
