import { useEffect, useState } from 'react'
import { CloudOff, Factory, Plus, Save, Sun, Zap } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { isoDate, post, put, useApi } from '../api.js'
import { Alert, Badge, Button, Card, ErrorBox, Field, Loading, PageHeader, StatCard, Table, Tabs, inputCls, num, useToast } from '../components/ui.jsx'
import Reports from './Reports.jsx'
import PublicInfo from './PublicInfo.jsx'

function EmissionFactor({ value, onSaved }) {
  const toast = useToast()
  const [v, setV] = useState(String(value))
  const [error, setError] = useState('')
  useEffect(() => setV(String(value)), [value])
  const save = async () => {
    setError('')
    try { await put('/api/settings', { emission_factor: v }); toast('Emission factor saved.'); onSaved() } catch (e) { setError(e.message) }
  }
  return (
    <Card title="Emission factor" subtitle="Demonstration value: kg of CO₂ per kWh of grid electricity">
      <div className="space-y-3">
        {error && <Alert type="error">{error}</Alert>}
        <input className={inputCls} value={v} onChange={(e) => setV(e.target.value)} aria-label="Emission factor" />
        <Button icon={Save} onClick={save}>Save factor</Button>
        <p className="text-xs text-slate-500">Carbon = (total kWh − renewable kWh) × factor.</p>
      </div>
    </Card>
  )
}

function RenewableForm({ buildings, onSaved }) {
  const toast = useToast()
  const [form, setForm] = useState({ building_id: '', record_date: isoDate(new Date(Date.now() - 864e5)), renewable_kwh: '' })
  const [error, setError] = useState({})
  const submit = async () => {
    setError({})
    try {
      await post('/api/renewable', { ...form, building_id: form.building_id ? Number(form.building_id) : null })
      toast('Renewable electricity recorded.'); setForm({ ...form, renewable_kwh: '' }); onSaved()
    } catch (e) { setError({ [e.field || 'general']: e.message }) }
  }
  return (
    <Card title="Record renewable electricity" subtitle="Solar or other renewable kWh used by a building on a day">
      <div className="space-y-4">
        {error.general && <Alert type="error">{error.general}</Alert>}
        <Field label="Building" error={error.building_id}>
          <select className={inputCls} value={form.building_id} onChange={(e) => setForm({ ...form, building_id: e.target.value })}>
            <option value="">Choose a building...</option>
            {buildings.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </select>
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Date" error={error.record_date}><input type="date" className={inputCls} max={isoDate()} value={form.record_date} onChange={(e) => setForm({ ...form, record_date: e.target.value })} /></Field>
          <Field label="Renewable (kWh)" error={error.renewable_kwh}><input className={inputCls} inputMode="decimal" value={form.renewable_kwh} onChange={(e) => setForm({ ...form, renewable_kwh: e.target.value })} /></Field>
        </div>
        <Button icon={Plus} onClick={submit}>Save record</Button>
      </div>
    </Card>
  )
}

function Overview() {
  const toast = useToast()
  const sus = useApi('/api/sustainability')
  const buildings = useApi('/api/buildings')
  const recent = useApi('/api/renewable')
  const [month, setMonth] = useState(isoDate().slice(0, 7))
  const [monthError, setMonthError] = useState('')
  const refresh = () => { sus.reload(); recent.reload() }
  if (sus.error) return <ErrorBox message={sus.error} />
  if (!sus.data) return <Loading />
  const d = sus.data, t = d.totals

  const saveMonth = async () => {
    setMonthError('')
    try {
      const r = await post('/api/sustainability/history', { month })
      toast(`Record for ${r.month} ${r.updated ? 'updated' : 'saved'}.`); sus.reload()
    } catch (e) { setMonthError(e.message) }
  }
  const tone = { High: 'red', Medium: 'amber', Low: 'green' }

  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2 2xl:grid-cols-4">
        <StatCard icon={Zap} label="Total consumption" value={`${num(t.total_kwh)} kWh`} tone="amber" />
        <StatCard icon={Sun} label="Renewable electricity" value={`${num(t.renewable_kwh)} kWh`} hint={`${t.renewable_pct}% of total`} />
        <StatCard icon={Factory} label="Estimated carbon emissions" value={`${num(t.carbon_kg)} kg CO₂`} tone="red" hint={`Factor ${d.emission_factor} kg per kWh`} />
        <StatCard icon={CloudOff} label="Emissions avoided" value={`${num(t.avoided_kg)} kg CO₂`} tone="blue" hint="by using renewable electricity" />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <Card title="Grid vs renewable electricity" subtitle="Monthly kWh">
          <div className="h-64"><ResponsiveContainer>
            <BarChart data={d.monthly}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e3f1e6" /><XAxis dataKey="month" fontSize={12} /><YAxis fontSize={12} width={50} />
              <Tooltip formatter={(v) => `${num(v)} kWh`} /><Legend />
              <Bar dataKey="grid_kwh" name="Grid" stackId="a" fill="#94a3b8" />
              <Bar dataKey="renewable_kwh" name="Renewable" stackId="a" fill="#1f8a4c" />
            </BarChart>
          </ResponsiveContainer></div>
        </Card>
        <Card title="Carbon emissions" subtitle="Monthly kg CO₂: emitted vs avoided">
          <div className="h-64"><ResponsiveContainer>
            <LineChart data={d.monthly}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e3f1e6" /><XAxis dataKey="month" fontSize={12} /><YAxis fontSize={12} width={50} />
              <Tooltip formatter={(v) => `${num(v)} kg`} /><Legend />
              <Line dataKey="carbon_kg" name="Emitted" stroke="#be123c" strokeWidth={2} />
              <Line dataKey="avoided_kg" name="Avoided" stroke="#1f8a4c" strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer></div>
        </Card>
      </div>

      <Card title="Environmental performance by building" className="mt-6">
        <Table rows={d.by_building} columns={[
          { key: 'building', label: 'Building' },
          { key: 'total_kwh', label: 'Total kWh', right: true, render: (r) => num(r.total_kwh) },
          { key: 'renewable_kwh', label: 'Renewable kWh', right: true, render: (r) => num(r.renewable_kwh) },
          { key: 'renewable_pct', label: 'Renewable share', right: true, render: (r) => `${r.renewable_pct}%` },
          { key: 'carbon_kg', label: 'Carbon (kg CO₂)', right: true, render: (r) => num(r.carbon_kg) },
          { key: 'avoided_kg', label: 'Avoided (kg CO₂)', right: true, render: (r) => num(r.avoided_kg) },
        ]} />
      </Card>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div className="space-y-6">
          <RenewableForm buildings={buildings.data || []} onSaved={refresh} />
          <EmissionFactor value={d.emission_factor} onSaved={refresh} />
        </div>
        <Card title="Recent renewable records" subtitle="Latest 30 entries">
          <Table maxHeight="26rem" rows={recent.data || []} columns={[
            { key: 'record_date', label: 'Date' }, { key: 'building', label: 'Building' },
            { key: 'renewable_kwh', label: 'Renewable kWh', right: true, render: (r) => num(r.renewable_kwh) },
          ]} />
        </Card>
      </div>

      <Card title="Historical environmental records" subtitle="Save a monthly snapshot of consumption, renewable share and carbon. Saving a month again updates it." className="mt-6"
        action={
          <div className="flex items-center gap-2">
            <input type="month" className={`${inputCls} !w-auto`} value={month} onChange={(e) => setMonth(e.target.value)} aria-label="Month" />
            <Button icon={Save} onClick={saveMonth}>Save month</Button>
          </div>
        }>
        {monthError && <div className="mb-3"><Alert type="error">{monthError}</Alert></div>}
        <Table rows={d.history} empty="No monthly records saved yet." columns={[
          { key: 'month', label: 'Month' },
          { key: 'total_kwh', label: 'Total kWh', right: true, render: (r) => num(r.total_kwh) },
          { key: 'renewable_kwh', label: 'Renewable kWh', right: true, render: (r) => num(r.renewable_kwh) },
          { key: 'renewable_pct', label: 'Renewable %', right: true, render: (r) => `${r.renewable_pct}%` },
          { key: 'carbon_kg', label: 'Carbon kg CO₂', right: true, render: (r) => num(r.carbon_kg) },
          { key: 'emission_factor', label: 'Factor', right: true },
          { key: 'recorded_on', label: 'Saved on' },
        ]} />
      </Card>

      <Card title="Energy-saving recommendations" subtitle="Generated from the stored consumption, alert and renewable data" className="mt-6">
        <ul className="divide-y divide-leaf-100">
          {d.recommendations.map((r, i) => (
            <li key={i} className="flex gap-3 py-3">
              <div className="pt-0.5"><Badge tone={tone[r.priority]}>{r.priority}</Badge></div>
              <div><p className="font-medium text-slate-900">{r.title}</p><p className="text-sm text-slate-600">{r.detail}</p></div>
            </li>
          ))}
        </ul>
      </Card>
    </>
  )
}

export default function Sustainability() {
  const [tab, setTab] = useState('sustainability')
  return (
    <>
      <PageHeader title="Sustainability & Reports" subtitle="Track renewable electricity and carbon emissions, download the three reports and read public tariff and renewable-energy information." />
      <Tabs active={tab} onChange={setTab} tabs={[
        { id: 'sustainability', label: 'Sustainability' }, { id: 'reports', label: 'Reports' }, { id: 'public', label: 'Public information' },
      ]} />
      {tab === 'sustainability' && <Overview />}
      {tab === 'reports' && <Reports />}
      {tab === 'public' && <PublicInfo />}
    </>
  )
}
