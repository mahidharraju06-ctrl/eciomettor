import { useEffect, useState, useCallback } from 'react'

// Every call goes to the Flask backend (proxied from /api by Vite).
export async function api(path, { method = 'GET', body } = {}) {
  const res = await fetch(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  })
  let data = null
  try { data = await res.json() } catch { /* not JSON */ }
  if (!res.ok) {
    const err = new Error(data?.error || `Request failed (${res.status})`)
    err.field = data?.field
    err.status = res.status
    throw err
  }
  return data
}
export const get = (path) => api(path)
export const post = (path, body) => api(path, { method: 'POST', body })
export const put = (path, body) => api(path, { method: 'PUT', body })
export const del = (path) => api(path, { method: 'DELETE' })

// Build ?a=1&b=2 and skip empty values
export const qs = (params) => {
  const p = Object.entries(params).filter(([, v]) => v !== '' && v != null)
  return p.length ? '?' + p.map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&') : ''
}

// Load data from the API; call reload() after changing something.
export function useApi(path) {
  const [state, setState] = useState({ data: null, loading: !!path, error: null })
  const [tick, setTick] = useState(0)
  useEffect(() => {
    if (!path) return
    let alive = true
    setState((s) => ({ ...s, loading: true, error: null }))
    get(path)
      .then((data) => alive && setState({ data, loading: false, error: null }))
      .catch((e) => alive && setState((s) => ({ ...s, loading: false, error: e.message })))
    return () => { alive = false }
  }, [path, tick])
  const reload = useCallback(() => setTick((t) => t + 1), [])
  return { ...state, reload }
}

export function useDebounced(value, ms = 250) {
  const [v, setV] = useState(value)
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t) }, [value, ms])
  return v
}

// Local date as YYYY-MM-DD
export const isoDate = (d = new Date()) => d.toLocaleDateString('en-CA')
