import { createContext, useCallback, useContext, useState } from 'react'
import { AlertTriangle, CheckCircle2, Download, Info, X, Loader2 } from 'lucide-react'

export const COLORS = ['#1f8a4c', '#0e7490', '#b45309', '#7c3aed', '#be123c', '#65a30d']

export const num = (n, d = 2) => (n == null ? '-' : Number(n).toLocaleString('en-IN', { maximumFractionDigits: d, minimumFractionDigits: 0 }))
export const inr = (n) => (n == null ? '-' : '₹' + Number(n).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }))

export const inputCls =
  'w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 ' +
  'focus:border-leaf-600 focus:outline-none focus:ring-2 focus:ring-leaf-200 disabled:bg-slate-100 disabled:text-slate-500'

export function PageHeader({ title, subtitle, children }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold text-forest-900">{title}</h1>
        {subtitle && <p className="mt-1 max-w-2xl text-sm text-slate-600">{subtitle}</p>}
      </div>
      <div className="flex flex-wrap gap-2">{children}</div>
    </div>
  )
}

export function Card({ title, subtitle, action, children, className = '' }) {
  return (
    <section className={`rounded-lg border border-leaf-200 bg-white shadow-sm ${className}`}>
      {(title || action) && (
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-leaf-100 px-5 py-3">
          <div>
            <h2 className="font-semibold text-forest-900">{title}</h2>
            {subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  )
}

const TONES = {
  green: 'bg-leaf-100 text-leaf-700',
  blue: 'bg-cyan-100 text-cyan-800',
  amber: 'bg-amber-100 text-amber-800',
  red: 'bg-red-100 text-red-700',
  slate: 'bg-slate-100 text-slate-700',
}

export function StatCard({ icon: Icon, label, value, hint, tone = 'green' }) {
  return (
    <div className="flex items-start gap-4 rounded-lg border border-leaf-200 bg-white p-4 shadow-sm">
      <div className={`rounded-md p-2.5 ${TONES[tone]}`}><Icon size={22} /></div>
      <div className="min-w-0">
        <p className="text-sm text-slate-600">{label}</p>
        <p className="break-words text-xl font-semibold text-slate-900 sm:text-2xl">{value}</p>
        {hint && <p className="mt-0.5 text-xs text-slate-500">{hint}</p>}
      </div>
    </div>
  )
}

export function Badge({ tone = 'slate', children }) {
  return <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-medium ${TONES[tone]}`}>{children}</span>
}

const VARIANTS = {
  primary: 'bg-leaf-600 text-white hover:bg-leaf-700 disabled:bg-leaf-200',
  secondary: 'border border-leaf-600 bg-white text-leaf-700 hover:bg-leaf-50 disabled:opacity-50',
  danger: 'border border-red-300 bg-white text-red-700 hover:bg-red-50 disabled:opacity-50',
  ghost: 'text-slate-700 hover:bg-slate-100 disabled:opacity-50',
}
export function Button({ variant = 'primary', icon: Icon, size = 'md', loading, children, className = '', ...props }) {
  const pad = size === 'sm' ? 'px-2.5 py-1 text-xs' : 'px-4 py-2 text-sm'
  return (
    <button
      type="button"
      {...props}
      disabled={props.disabled || loading}
      className={`inline-flex items-center justify-center gap-1.5 rounded-md font-medium transition-colors disabled:cursor-not-allowed ${pad} ${VARIANTS[variant]} ${className}`}
    >
      {loading ? <Loader2 size={15} className="animate-spin" /> : Icon && <Icon size={size === 'sm' ? 13 : 16} />}
      {children}
    </button>
  )
}

// A real file download served by the backend
export function DownloadButton({ href, children, variant = 'secondary', size = 'md' }) {
  const pad = size === 'sm' ? 'px-2.5 py-1 text-xs' : 'px-4 py-2 text-sm'
  return (
    <a href={href} download className={`inline-flex items-center gap-1.5 rounded-md font-medium transition-colors ${pad} ${VARIANTS[variant]}`}>
      <Download size={size === 'sm' ? 13 : 16} />
      {children}
    </a>
  )
}

export function Field({ label, error, hint, children }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-slate-700">{label}</span>
      {children}
      {error ? <span className="mt-1 block text-xs text-red-600">{error}</span> : hint && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
    </label>
  )
}

export function Alert({ type = 'info', title, children, onClose }) {
  const styles = {
    info: ['border-cyan-200 bg-cyan-50 text-cyan-900', Info],
    success: ['border-leaf-200 bg-leaf-50 text-leaf-700', CheckCircle2],
    warning: ['border-amber-300 bg-amber-50 text-amber-900', AlertTriangle],
    error: ['border-red-200 bg-red-50 text-red-800', AlertTriangle],
  }[type]
  const Icon = styles[1]
  return (
    <div role="alert" className={`flex items-start gap-2.5 rounded-md border px-3.5 py-2.5 text-sm ${styles[0]}`}>
      <Icon size={18} className="mt-0.5 shrink-0" />
      <div className="flex-1">{title && <p className="font-semibold">{title}</p>}{children}</div>
      {onClose && <button onClick={onClose} aria-label="Dismiss"><X size={16} /></button>}
    </div>
  )
}

export function Loading({ text = 'Loading...' }) {
  return <div className="flex items-center gap-2 py-8 text-sm text-slate-500"><Loader2 className="animate-spin" size={18} />{text}</div>
}

export function ErrorBox({ message }) {
  return <Alert type="error" title="Could not load data">{message}. Make sure the Flask backend is running on port 5000.</Alert>
}

export function Table({ columns, rows, empty = 'No records found.', maxHeight }) {
  return (
    <div className="overflow-auto rounded-md border border-leaf-100" style={maxHeight ? { maxHeight } : undefined}>
      <table className="w-full min-w-max text-left text-sm">
        <thead className="sticky top-0 bg-leaf-100 text-forest-900">
          <tr>{columns.map((c) => <th key={c.key} className={`whitespace-nowrap px-3 py-2 font-semibold ${c.right ? 'text-right' : ''}`}>{c.label}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-leaf-100">
          {rows.length === 0 && <tr><td colSpan={columns.length} className="px-3 py-8 text-center text-slate-500">{empty}</td></tr>}
          {rows.map((r, i) => (
            <tr key={r.id ?? r.bill_id ?? i} className="hover:bg-leaf-50">
              {columns.map((c) => <td key={c.key} className={`whitespace-nowrap px-3 py-2 ${c.right ? 'text-right tabular-nums' : ''}`}>{c.render ? c.render(r) : r[c.key]}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Modal({ title, onClose, children }) {
  return (
    <div className="fixed inset-0 z-40 flex items-start justify-center overflow-y-auto bg-black/40 p-4 pt-16" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-label={title} className="w-full max-w-lg rounded-lg bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-leaf-100 px-5 py-3">
          <h3 className="font-semibold text-forest-900">{title}</h3>
          <button onClick={onClose} aria-label="Close"><X size={18} /></button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  )
}

export function Tabs({ tabs, active, onChange }) {
  return (
    <div className="mb-5 flex gap-1 overflow-x-auto border-b border-leaf-200">
      {tabs.map((t) => (
        <button key={t.id} onClick={() => onChange(t.id)}
          className={`whitespace-nowrap border-b-2 px-4 py-2 text-sm font-medium ${active === t.id ? 'border-leaf-600 text-leaf-700' : 'border-transparent text-slate-600 hover:text-slate-900'}`}>
          {t.label}
        </button>
      ))}
    </div>
  )
}

// ----- toast messages (shown for a few seconds after an action)
const ToastCtx = createContext(() => {})
export const useToast = () => useContext(ToastCtx)

export function ToastProvider({ children }) {
  const [items, setItems] = useState([])
  const toast = useCallback((message, type = 'success') => {
    const id = Math.random()
    setItems((s) => [...s, { id, message, type }])
    setTimeout(() => setItems((s) => s.filter((t) => t.id !== id)), 4000)
  }, [])
  return (
    <ToastCtx.Provider value={toast}>
      {children}
      <div className="fixed bottom-4 right-4 z-50 flex w-80 flex-col gap-2">
        {items.map((t) => <Alert key={t.id} type={t.type}>{t.message}</Alert>)}
      </div>
    </ToastCtx.Provider>
  )
}
