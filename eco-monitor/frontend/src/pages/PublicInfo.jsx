import { useState } from 'react'
import { ExternalLink, RefreshCw } from 'lucide-react'
import { post, useApi } from '../api.js'
import { Alert, Button, Card, ErrorBox, Loading } from '../components/ui.jsx'

function Source({ info, onFetched }) {
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const shown = result || info

  const fetchNow = async () => {
    setBusy(true)
    try { setResult(await post('/api/public-info/fetch', { source: info.source })); onFetched() }
    catch (e) { setResult({ ...info, error: e.message }) }
    finally { setBusy(false) }
  }

  return (
    <Card title={shown.name} subtitle={shown.topic}
      action={<Button size="sm" icon={RefreshCw} loading={busy} onClick={fetchNow}>Fetch latest</Button>}>
      <p className="mb-3 text-sm">
        Source: <a className="inline-flex items-center gap-1 text-leaf-700 underline" href={shown.url} target="_blank" rel="noreferrer">{shown.url}<ExternalLink size={12} /></a>
        <span className="ml-3 text-slate-500">Retrieved: {shown.retrieved_on || 'not fetched yet'}</span>
      </p>
      {shown.error && <div className="mb-3"><Alert type="error" title="Could not extract information">{shown.error}</Alert></div>}
      {shown.page_title && <p className="mb-2 text-sm text-slate-600">Page title: <b>{shown.page_title}</b></p>}
      {shown.items.length > 0 ? (
        <ul className="divide-y divide-leaf-100 text-sm">
          {shown.items.map((i) => (
            <li key={i.link} className="py-2">
              <a href={i.link} target="_blank" rel="noreferrer" className="text-leaf-700 hover:underline">{i.text}</a>
            </li>
          ))}
        </ul>
      ) : !shown.error && <p className="text-sm text-slate-500">Nothing fetched yet. Press “Fetch latest”.</p>}
    </Card>
  )
}

export default function PublicInfo() {
  const { data, error, loading, reload } = useApi('/api/public-info')
  if (error) return <ErrorBox message={error} />
  if (loading && !data) return <Loading />
  return (
    <div className="space-y-6">
      <Alert type="info" title="How this works">
        The backend uses Python <b>Requests</b> to download the home page of each official website (after checking its robots.txt) and <b>BeautifulSoup</b> to pick out
        links about tariffs and renewable energy. Each result shows its source link and retrieval date. If a site is unreachable you will see the reason here.
      </Alert>
      {data.map((s) => <Source key={s.source} info={s} onFetched={reload} />)}
    </div>
  )
}
