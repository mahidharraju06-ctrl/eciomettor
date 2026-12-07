import { useState } from 'react'
import { Pencil, Plus, Search, Trash2 } from 'lucide-react'
import { del, get, post, put, qs, useApi, useDebounced } from '../api.js'
import { Alert, Badge, Button, Card, ErrorBox, Field, Loading, Modal, PageHeader, Table, Tabs, inputCls, useToast } from '../components/ui.jsx'

// One reusable add / edit / search / delete tab for consumers, buildings and meters.
function CrudTab({ title, noun, endpoint, columns, fields, getDefaults, nameOf, onChanged }) {
  const toast = useToast()
  const [q, setQ] = useState('')
  const search = useDebounced(q)
  const { data, loading, error, reload } = useApi(`${endpoint}${qs({ q: search })}`)
  const [modal, setModal] = useState(null) // { item } ; item === null means "add"
  const [form, setForm] = useState({})
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [saving, setSaving] = useState(false)

  const openAdd = async () => {
    setForm({ ...(getDefaults ? await getDefaults() : {}) }); setErrors({}); setFormError(''); setModal({ item: null })
  }
  const openEdit = (item) => { setForm({ ...item }); setErrors({}); setFormError(''); setModal({ item }) }
  const set = (name, value) => setForm((f) => ({ ...f, [name]: value }))

  const save = async () => {
    setSaving(true); setErrors({}); setFormError('')
    const payload = {}
    fields.forEach((f) => { payload[f.name] = f.numeric && form[f.name] !== '' && form[f.name] != null ? Number(form[f.name]) : form[f.name] ?? '' })
    try {
      if (modal.item) await put(`${endpoint}/${modal.item.id}`, payload)
      else await post(endpoint, payload)
      toast(`${noun} ${modal.item ? 'updated' : 'added'}.`)
      setModal(null); reload(); onChanged()
    } catch (e) {
      if (e.field) setErrors({ [e.field]: e.message }); else setFormError(e.message)
    } finally { setSaving(false) }
  }

  const remove = async (item) => {
    if (!window.confirm(`Delete ${nameOf(item)}? This cannot be undone.`)) return
    try { await del(`${endpoint}/${item.id}`); toast(`${noun} deleted.`); reload(); onChanged() }
    catch (e) { toast(e.message, 'error') }
  }

  const cols = [...columns, {
    key: 'actions', label: 'Actions',
    render: (r) => (
      <div className="flex gap-1.5">
        <Button size="sm" variant="secondary" icon={Pencil} onClick={() => openEdit(r)}>Edit</Button>
        <Button size="sm" variant="danger" icon={Trash2} onClick={() => remove(r)}>Delete</Button>
      </div>
    ),
  }]

  return (
    <Card title={title} action={<Button icon={Plus} onClick={openAdd}>Add {noun}</Button>}>
      <div className="relative mb-4 max-w-sm">
        <Search size={16} className="absolute left-3 top-2.5 text-slate-400" />
        <input className={`${inputCls} pl-9`} placeholder={`Search ${title.toLowerCase()}...`} value={q} onChange={(e) => setQ(e.target.value)} aria-label={`Search ${title}`} />
      </div>
      {error ? <ErrorBox message={error} /> : loading && !data ? <Loading /> : <Table columns={cols} rows={data || []} empty={`No ${title.toLowerCase()} match your search.`} />}

      {modal && (
        <Modal title={`${modal.item ? 'Edit' : 'Add'} ${noun}`} onClose={() => setModal(null)}>
          <div className="space-y-4">
            {formError && <Alert type="error">{formError}</Alert>}
            {fields.map((f) => (
              <Field key={f.name} label={f.label} error={errors[f.name]} hint={f.hint}>
                {f.type === 'select' ? (
                  <select className={inputCls} value={form[f.name] ?? ''} disabled={f.lockOnEdit && !!modal.item} onChange={(e) => set(f.name, e.target.value)}>
                    <option value="">Choose...</option>
                    {f.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                  </select>
                ) : (
                  <input className={inputCls} type={f.type || 'text'} value={form[f.name] ?? ''} placeholder={f.placeholder} maxLength={f.maxLength}
                    disabled={f.lockOnEdit && !!modal.item} onChange={(e) => set(f.name, e.target.value)} />
                )}
              </Field>
            ))}
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="ghost" onClick={() => setModal(null)}>Cancel</Button>
              <Button loading={saving} onClick={save}>Save {noun}</Button>
            </div>
          </div>
        </Modal>
      )}
    </Card>
  )
}

export default function Management() {
  const [tab, setTab] = useState('consumers')
  const consumers = useApi('/api/consumers')
  const buildings = useApi('/api/buildings')
  const refresh = () => { consumers.reload(); buildings.reload() }
  const toOpts = (rows, label) => (rows || []).map((r) => ({ value: r.id, label: label(r) }))

  return (
    <>
      <PageHeader title="Management" subtitle="Add, edit, search and manage consumers, buildings (residential or commercial) and their electricity meters." />
      <Tabs active={tab} onChange={setTab} tabs={[{ id: 'consumers', label: 'Consumers' }, { id: 'buildings', label: 'Buildings' }, { id: 'meters', label: 'Meters' }]} />

      {tab === 'consumers' && (
        <CrudTab title="Consumers" noun="consumer" endpoint="/api/consumers" onChanged={refresh} nameOf={(r) => r.name}
          getDefaults={async () => ({ consumer_id: (await get('/api/next-ids')).consumer_id })}
          columns={[
            { key: 'consumer_id', label: 'Consumer ID' }, { key: 'name', label: 'Name' }, { key: 'phone', label: 'Phone' },
            { key: 'address', label: 'Address' }, { key: 'buildings', label: 'Buildings', right: true },
          ]}
          fields={[
            { name: 'consumer_id', label: 'Consumer ID', placeholder: 'CON-006', hint: 'Format: CON- and 3 digits', lockOnEdit: true },
            { name: 'name', label: 'Full name', placeholder: 'Priya Menon' },
            { name: 'phone', label: 'Phone number', placeholder: '9845012399', hint: '10-digit mobile number', maxLength: 10 },
            { name: 'address', label: 'Address', placeholder: '21 Rose Garden Road, Bengaluru' },
          ]} />
      )}

      {tab === 'buildings' && (
        <CrudTab title="Buildings" noun="building" endpoint="/api/buildings" onChanged={refresh} nameOf={(r) => r.name}
          columns={[
            { key: 'name', label: 'Building' },
            { key: 'type', label: 'Type', render: (r) => <Badge tone={r.type === 'Residential' ? 'green' : 'blue'}>{r.type}</Badge> },
            { key: 'address', label: 'Address' }, { key: 'consumer', label: 'Owner', render: (r) => `${r.consumer} (${r.consumer_code})` },
            { key: 'meters', label: 'Meters', right: true },
          ]}
          fields={[
            { name: 'name', label: 'Building name', placeholder: 'Maple Court' },
            { name: 'type', label: 'Building type', type: 'select', options: [{ value: 'Residential', label: 'Residential' }, { value: 'Commercial', label: 'Commercial' }] },
            { name: 'address', label: 'Address' },
            { name: 'consumer_id', label: 'Owner (consumer)', type: 'select', numeric: true, options: toOpts(consumers.data, (c) => `${c.consumer_id} - ${c.name}`) },
          ]} />
      )}

      {tab === 'meters' && (
        <CrudTab title="Meters" noun="meter" endpoint="/api/meters" onChanged={refresh} nameOf={(r) => r.meter_number}
          getDefaults={async () => ({ meter_number: (await get('/api/next-ids')).meter_number, status: 'Active' })}
          columns={[
            { key: 'meter_number', label: 'Meter number' }, { key: 'building', label: 'Building' },
            { key: 'type', label: 'Type', render: (r) => <Badge tone={r.type === 'Residential' ? 'green' : 'blue'}>{r.type}</Badge> },
            { key: 'installed_on', label: 'Installed' },
            { key: 'last_reading', label: 'Last reading (kWh)', right: true, render: (r) => r.last_reading ?? '-' },
            { key: 'status', label: 'Status', render: (r) => <Badge tone={r.status === 'Active' ? 'green' : 'slate'}>{r.status}</Badge> },
          ]}
          fields={[
            { name: 'meter_number', label: 'Meter number', placeholder: 'MTR-10006', hint: 'Format: MTR- and 5 digits', lockOnEdit: true },
            { name: 'building_id', label: 'Building', type: 'select', numeric: true, options: toOpts(buildings.data, (b) => `${b.name} (${b.type})`) },
            { name: 'installed_on', label: 'Installation date', type: 'date' },
            { name: 'status', label: 'Status', type: 'select', options: [{ value: 'Active', label: 'Active' }, { value: 'Inactive', label: 'Inactive' }] },
          ]} />
      )}
    </>
  )
}
