import { useEffect, useState } from 'react'
import { BarChart3, Building2, Gauge, LayoutDashboard, Leaf, Menu, Receipt, X } from 'lucide-react'
import Dashboard from './pages/Dashboard.jsx'
import Management from './pages/Management.jsx'
import Consumption from './pages/Consumption.jsx'
import Bills from './pages/Bills.jsx'
import Analytics from './pages/Analytics.jsx'
import Sustainability from './pages/Sustainability.jsx'

const PAGES = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, view: Dashboard },
  { id: 'management', label: 'Management', icon: Building2, view: Management },
  { id: 'consumption', label: 'Consumption', icon: Gauge, view: Consumption },
  { id: 'bills', label: 'Electricity Bills', icon: Receipt, view: Bills },
  { id: 'analytics', label: 'Analytics', icon: BarChart3, view: Analytics },
  { id: 'sustainability', label: 'Sustainability & Reports', icon: Leaf, view: Sustainability },
]

const fromHash = () => PAGES.find((p) => p.id === window.location.hash.slice(1))?.id || 'dashboard'

export default function App() {
  const [page, setPage] = useState(fromHash)
  const [open, setOpen] = useState(false)
  useEffect(() => {
    const onHash = () => setPage(fromHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  const go = (id) => { window.location.hash = id; setPage(id); setOpen(false) }
  const View = PAGES.find((p) => p.id === page).view

  return (
    <div className="min-h-screen lg:flex">
      <header className="flex items-center justify-between bg-forest-900 px-4 py-3 text-white lg:hidden">
        <span className="flex items-center gap-2 font-semibold"><Leaf size={20} /> EcoWatt Monitor</span>
        <button onClick={() => setOpen(!open)} aria-label="Toggle menu">{open ? <X /> : <Menu />}</button>
      </header>

      <aside className={`${open ? 'block' : 'hidden'} w-full shrink-0 bg-forest-900 text-leaf-100 lg:sticky lg:top-0 lg:block lg:h-screen lg:w-64`}>
        <div className="hidden items-center gap-3 border-b border-forest-700 px-5 py-5 lg:flex">
          <div className="rounded-md bg-leaf-600 p-2 text-white"><Leaf size={22} /></div>
          <div>
            <p className="font-semibold leading-tight text-white">EcoWatt Monitor</p>
          </div>
        </div>
        <nav className="space-y-1 p-3">
          {PAGES.map(({ id, label, icon: Icon }) => (
            <button key={id} onClick={() => go(id)} aria-current={page === id ? 'page' : undefined}
              className={`flex w-full items-center gap-3 rounded-md px-3 py-2.5 text-left text-sm font-medium transition-colors ${page === id ? 'bg-white text-forest-900' : 'hover:bg-forest-800'}`}>
              <Icon size={18} /> {label}
            </button>
          ))}
        </nav>
        <p className="absolute bottom-4 left-5 hidden text-xs text-leaf-200/80 lg:block">Fictional demonstration data</p>
      </aside>

      <main className="min-w-0 flex-1 p-4 sm:p-6 lg:p-8">
        <View key={page} />
      </main>
    </div>
  )
}
