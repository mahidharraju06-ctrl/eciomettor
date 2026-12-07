import { useEffect, useState } from 'react'
import { ArrowDown, ArrowUp, Gauge, Save, Sigma, TrendingUp } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { isoDate, post, qs, useApi } from '../api.js'
import { Alert, Badge, Button, Card, ErrorBox, Field, Loading, PageHeader, StatCard, Table, Tabs, inputCls, num, useToast } from '../components/ui.jsx'

function ReadingForm({ meters, onSaved }) {
  const toast = useToast()
  const active = meters.filter((m) => m.status === 'Active')
  const [meterId, setMeterId] = useState('')
  const [date, setDate] = useState(isoDate())
  const [value, setValue] = useState('')
  const [error, setError] = useState({})
  const [result, setResult] = useState(null)
  const [saving, setSaving] = useState(false)
  const prev = useApi(meterId ? `/api/readings/previous?meter_id=${meterId}&_=${result?.reading_date}${result?.meter}` : null)

  const previous = prev.data?.previous
  const diff = previous && value !== '' && !isNaN(value) ? Number(value) - previous.reading_value : null

  const submit = async () => {
    setSaving(true); setError({}); setResult(null)
    try {
      const r = await post('/api/readings', { meter_id: meterId ? Number(meterId) : null, reading_date: date, reading_value: value })
      setResult(r); setValue('')
      toast(r.opening ? 'Opening reading saved.' : `Reading saved. Consumption: ${num(r.consumption)} kWh.`)
      onSaved()
    } catch (e) { setError({ [e.field || 'general']: e.message }) }
    finally { setSaving(false) }
  }

  return (
    <Card title="Enter meter reading" subtitle="The previous reading is fetched automatically; consumption = current - previous">
      <div className="space-y-4">
        {error.general && <Alert type="error">{error.general}</Alert>}
        <Field label="Meter" error={error.meter_id}>
          <select className={inputCls} value={meterId} onChange={(e) => { setMeterId(e.target.value); setResult(null) }}>
            <option value="">Choose a meter...</option>
            {active.map((m) => <option key={m.id} value={m.id}>{m.meter_number} - {m.building}</option>)}
          </select>
        </Field>
        {meterId && (
          <div className="rounded-md bg-leaf-50 px-3 py-2 text-sm">
            {prev.loading ? 'Looking up previous reading...' : previous
              ? <>Previous reading: <b>{num(previous.reading_value)} kWh</b> on {previous.reading_date}</>
              : 'No previous reading. This will be saved as the opening reading (consumption 0).'}
          </div>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Reading date" error={error.reading_date}>
            <input type="date" className={inputCls} value={date} max={isoDate()} onChange={(e) => setDate(e.target.value)} />
          </Field>
          <Field label="Current reading (kWh)" error={error.reading_value}>
            <input className={inputCls} inputMode="decimal" placeholder="e.g. 4521.75" value={value} onChange={(e) => setValue(e.target.value)} />
          </Field>
        </div>
        {diff !== null && (
          <p className={`text-sm ${diff < 0 ? 'text-red-600' : 'text-slate-700'}`}>
            {diff < 0 ? 'Current reading is lower than the previous reading.' : <>Consumption will be <b>{num(diff)} kWh</b>.</>}
          </p>
        )}
        <Button icon={Save} loading={saving} onClick={submit} disabled={!meterId}>Save reading</Button>
        {result?.alert && (
          <Alert type="warning" title="Excessive consumption detected">
            {result.alert.building} used {num(result.alert.usage)} kWh, {result.alert.percent}% of its average ({num(result.alert.average)} kWh per day).
          </Alert>
        )}
      </div>
    </Card>
  )
}

function Summary({ buildings, version }) {
  const [period, setPeriod] = useState('daily')
  const [building, setBuilding] = useState('')
  const { data, loading, error } = useApi(`/api/consumption/summary${qs({ period, building_id: building, v: version })}`)
  const chart = data ? [...data.overall].slice(0, 14).reverse() : []

  return (
    <Card title="Consumption summary" subtitle="Grouped with Pandas; statistics calculated with NumPy"
      action={
        <div className="flex flex-wrap gap-2">
          <select className={`${inputCls} !w-auto`} value={building} onChange={(e) => setBuilding(e.target.value)} aria-label="Building">
            <option value="">All buildings</option>
            {buildings.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </select>
          <div className="flex overflow-hidden rounded-md border border-leaf-600">
            {['daily', 'weekly', 'monthly'].map((p) => (
              <button key={p} onClick={() => setPeriod(p)} className={`px-3 py-1.5 text-sm capitalize ${period === p ? 'bg-leaf-600 text-white' : 'bg-white text-leaf-700 hover:bg-leaf-50'}`}>{p}</button>
            ))}
          </div>
        </div>
      }>
      {error ? <ErrorBox message={error} /> : loading && !data ? <Loading /> : (
        <>
          <div className="mb-5 h-56">
            <ResponsiveContainer>
              <BarChart data={chart}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e3f1e6" />
                <XAxis dataKey="period" fontSize={11} tickFormatter={(v) => v.replace('Week of ', '').slice(period === 'monthly' ? 0 : 5)} />
                <YAxis fontSize={12} width={45} />
                <Tooltip formatter={(v) => [`${num(v)} kWh`, 'Total']} />
                <Bar dataKey="total_kwh" fill="#1f8a4c" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <Table maxHeight="22rem" rows={data.by_building} columns={[
            { key: 'period', label: period === 'daily' ? 'Date' : period === 'weekly' ? 'Week' : 'Month' },
            { key: 'building', label: 'Building' },
            { key: 'total_kwh', label: 'Total (kWh)', right: true, render: (r) => num(r.total_kwh) },
            { key: 'average_kwh', label: 'Average', right: true, render: (r) => num(r.average_kwh) },
            { key: 'max_kwh', label: 'Max', right: true, render: (r) => num(r.max_kwh) },
            { key: 'min_kwh', label: 'Min', right: true, render: (r) => num(r.min_kwh) },
            { key: 'readings', label: 'Readings', right: true },
          ]} />
        </>
      )}
    </Card>
  )
}

function History({ meters, version }) {
  const [meterId, setMeterId] = useState('')
  const { data, loading, error } = useApi(`/api/readings${qs({ meter_id: meterId, limit: 60, v: version })}`)
  return (
    <Card title="Reading history" subtitle="Most recent 60 readings"
      action={
        <select className={`${inputCls} !w-auto`} value={meterId} onChange={(e) => setMeterId(e.target.value)} aria-label="Meter">
          <option value="">All meters</option>
          {meters.map((m) => <option key={m.id} value={m.id}>{m.meter_number}</option>)}
        </select>
      }>
      {error ? <ErrorBox message={error} /> : loading && !data ? <Loading /> : (
        <Table maxHeight="26rem" rows={data} columns={[
          { key: 'reading_date', label: 'Date' }, { key: 'meter_number', label: 'Meter' }, { key: 'building', label: 'Building' },
          { key: 'reading_value', label: 'Reading (kWh)', right: true, render: (r) => num(r.reading_value) },
          { key: 'consumption', label: 'Consumption (kWh)', right: true, render: (r) => num(r.consumption) },
          { key: 'average', label: 'Avg per day', right: true, render: (r) => (r.average == null ? '-' : num(r.average)) },
          { key: 'status', label: 'Status', render: (r) => r.days === 0 ? <Badge>Opening</Badge> : r.high ? <Badge tone="red">High ({r.percent}%)</Badge> : <Badge tone="green">Normal</Badge> },
        ]} />
      )}
    </Card>
  )
}

export default function Consumption() {
  const [version, setVersion] = useState(0)
  const [tab, setTab] = useState('summary')
  const meters = useApi(`/api/meters?_=${version}`)
  const buildings = useApi('/api/buildings')
  const stats = useApi(`/api/consumption/stats?_=${version}`)
  const s = stats.data

  return (
    <>
      <PageHeader title="Consumption" subtitle="Record meter readings and review daily, weekly and monthly consumption." />
      {s && (
        <div className="mb-6 grid gap-4 sm:grid-cols-2 2xl:grid-cols-4">
          <StatCard icon={Sigma} label="Total consumption" value={`${num(s.total)} kWh`} hint={`${s.count} daily readings`} />
          <StatCard icon={TrendingUp} label="Average per reading" value={`${num(s.average)} kWh`} tone="blue" />
          <StatCard icon={ArrowUp} label="Maximum" value={`${num(s.maximum)} kWh`} tone="amber" />
          <StatCard icon={ArrowDown} label="Minimum" value={`${num(s.minimum)} kWh`} />
        </div>
      )}
      <div className="grid gap-6 2xl:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]">
        <div>{meters.data ? <ReadingForm meters={meters.data} onSaved={() => setVersion((v) => v + 1)} /> : <Loading />}</div>
        <div>
          <Tabs active={tab} onChange={setTab} tabs={[{ id: 'summary', label: 'Summary' }, { id: 'history', label: 'Reading history' }]} />
          {tab === 'summary' ? <Summary buildings={buildings.data || []} version={version} /> : <History meters={meters.data || []} version={version} />}
        </div>
      </div>
    </>
  )
}
