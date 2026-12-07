import { useEffect, useState } from 'react'
import { Receipt, Save } from 'lucide-react'
import { get, isoDate, post, put, qs, useApi, useDebounced } from '../api.js'
import { Alert, Badge, Button, Card, DownloadButton, ErrorBox, Field, Loading, PageHeader, Table, inputCls, inr, num, useToast } from '../components/ui.jsx'

function Tariffs() {
  const toast = useToast()
  const { data, reload } = useApi('/api/settings')
  const [form, setForm] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => { if (data) setForm({ tariff_residential: String(data.tariff_residential), tariff_commercial: String(data.tariff_commercial) }) }, [data])
  if (!form) return <Loading />
  const save = async () => {
    setError('')
    try { await put('/api/settings', form); toast('Tariff rates saved. New bills will use them.'); reload() } catch (e) { setError(e.message) }
  }
  return (
    <Card title="Tariff rates" subtitle="Demonstration rates, configurable">
      <div className="space-y-4">
        {error && <Alert type="error">{error}</Alert>}
        <Field label="Residential (₹ per kWh)"><input className={inputCls} value={form.tariff_residential} onChange={(e) => setForm({ ...form, tariff_residential: e.target.value })} /></Field>
        <Field label="Commercial (₹ per kWh)"><input className={inputCls} value={form.tariff_commercial} onChange={(e) => setForm({ ...form, tariff_commercial: e.target.value })} /></Field>
        <Button icon={Save} onClick={save}>Save rates</Button>
        <p className="text-xs text-slate-500">Existing bills keep the rate that was used when they were generated.</p>
      </div>
    </Card>
  )
}

function Generate({ meters, onDone }) {
  const toast = useToast()
  const now = new Date()
  const [meterId, setMeterId] = useState('')
  const [start, setStart] = useState(isoDate(new Date(now.getFullYear(), now.getMonth() - 1, 1)))
  const [end, setEnd] = useState(isoDate(new Date(now.getFullYear(), now.getMonth(), 0)))
  const [preview, setPreview] = useState(null)
  const [error, setError] = useState('')
  const [info, setInfo] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    setPreview(null); setError('')
    if (!meterId || meterId === 'all') return
    get(`/api/bills/preview${qs({ meter_id: meterId, period_start: start, period_end: end })}`).then(setPreview).catch((e) => setError(e.message))
  }, [meterId, start, end])

  const generate = async () => {
    setBusy(true); setError(''); setInfo(null)
    try {
      if (meterId === 'all') {
        const r = await post('/api/bills/bulk', { period_start: start, period_end: end })
        setInfo(r); toast(`${r.created.length} bill(s) generated.`)
      } else {
        const b = await post('/api/bills', { meter_id: Number(meterId), period_start: start, period_end: end })
        toast(`Bill ${b.bill_id} generated.`)
      }
      onDone()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  return (
    <Card title="Generate a bill" subtitle="Bill = units consumed in the period × tariff rate for the building type">
      <div className="space-y-4">
        <Field label="Meter">
          <select className={inputCls} value={meterId} onChange={(e) => { setMeterId(e.target.value); setInfo(null) }}>
            <option value="">Choose a meter...</option>
            <option value="all">All active meters</option>
            {meters.map((m) => <option key={m.id} value={m.id}>{m.meter_number} - {m.building} ({m.type})</option>)}
          </select>
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Period start"><input type="date" className={inputCls} value={start} onChange={(e) => setStart(e.target.value)} /></Field>
          <Field label="Period end"><input type="date" className={inputCls} value={end} onChange={(e) => setEnd(e.target.value)} /></Field>
        </div>
        {preview && (
          <div className="rounded-md bg-leaf-50 p-3 text-sm">
            <p><b>{num(preview.units)} kWh</b> × ₹{num(preview.rate)} per kWh ({preview.meter.type})</p>
            <p className="mt-1 text-lg font-semibold text-forest-900">{inr(preview.amount)}</p>
            <p className="text-xs text-slate-500">Based on {preview.reading_days} daily readings.</p>
          </div>
        )}
        {error && <Alert type="error">{error}</Alert>}
        {info && (
          <Alert type={info.created.length ? 'success' : 'warning'} title={`${info.created.length} bill(s) created`}>
            {info.skipped.map((s) => <p key={s}>Skipped {s}</p>)}
          </Alert>
        )}
        <Button icon={Receipt} loading={busy} disabled={!meterId} onClick={generate}>Generate bill</Button>
      </div>
    </Card>
  )
}

export default function Bills() {
  const [q, setQ] = useState('')
  const search = useDebounced(q)
  const [version, setVersion] = useState(0)
  const meters = useApi('/api/meters')
  const bills = useApi(`/api/bills${qs({ q: search, _: version })}`)
  const active = (meters.data || []).filter((m) => m.status === 'Active')

  return (
    <>
      <PageHeader title="Electricity Bills" subtitle="Generate bills from recorded consumption, keep a billing history and download each bill as a PDF.">
        <DownloadButton href="/api/reports/bills?format=csv">Bills CSV</DownloadButton>
        <DownloadButton href="/api/reports/bills?format=pdf">Bills report PDF</DownloadButton>
      </PageHeader>
      <div className="grid gap-6 lg:grid-cols-2">
        <Generate meters={active} onDone={() => setVersion((v) => v + 1)} />
        <Tariffs />
      </div>
      <Card title="Billing history" className="mt-6"
        action={<input className={`${inputCls} !w-64`} placeholder="Search bill, consumer, building..." value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search bills" />}>
        {bills.error ? <ErrorBox message={bills.error} /> : !bills.data ? <Loading /> : (
          <Table rows={bills.data} empty="No bills yet. Generate one above." columns={[
            { key: 'bill_id', label: 'Billing ID' }, { key: 'consumer', label: 'Consumer' },
            { key: 'building', label: 'Building', render: (r) => <>{r.building}<span className="block text-xs text-slate-500">{r.meter_number} · {r.type}</span></> },
            { key: 'period', label: 'Period', render: (r) => `${r.period_start} to ${r.period_end}` },
            { key: 'units', label: 'Units (kWh)', right: true, render: (r) => num(r.units) },
            { key: 'rate', label: 'Rate', right: true, render: (r) => `₹${num(r.rate)}` },
            { key: 'amount', label: 'Amount', right: true, render: (r) => <b>{inr(r.amount)}</b> },
            { key: 'pdf', label: 'Bill', render: (r) => <DownloadButton size="sm" href={`/api/bills/${r.bill_id}/pdf`}>PDF</DownloadButton> },
          ]} />
        )}
      </Card>
    </>
  )
}
