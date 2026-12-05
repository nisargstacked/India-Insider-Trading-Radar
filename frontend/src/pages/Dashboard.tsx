import { useCallback, useEffect, useState } from 'react'
import { Activity, ArrowLeft, BadgeCheck, Database, FileSearch, FileUp, Home, Link2, Menu, Radar, Search, ShieldCheck, X } from 'lucide-react'
import { motion } from 'motion/react'
import { api } from '../lib/api'
import type { Overview as OverviewData } from '../lib/types'
import Overview from './Overview'
import AlertsPage from './Alerts'
import { DisclosuresPage, IdentityPage, MatchReviewPage } from './DataPages'
import ImportsPage from './ImportsPage'

type Page = 'Overview' | 'Cluster alerts' | 'Disclosure feed' | 'Company identity' | 'Match review' | 'Import & sync'
const nav: { label: Page; icon: typeof Home }[] = [
  { label: 'Overview', icon: Home },
  { label: 'Cluster alerts', icon: Activity },
  { label: 'Disclosure feed', icon: FileSearch },
  { label: 'Company identity', icon: Link2 },
  { label: 'Match review', icon: BadgeCheck },
  { label: 'Import & sync', icon: FileUp },
]

export default function Dashboard({ onHome }: { onHome: () => void }) {
  const [page, setPage] = useState<Page>('Overview')
  const [overview, setOverview] = useState<OverviewData | null>(null)
  const [revision, setRevision] = useState(0)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [error, setError] = useState('')
  const refresh = useCallback(() => setRevision((value) => value + 1), [])
  useEffect(() => { api.overview().then(setOverview).catch((reason: Error) => setError(reason.message)) }, [revision])

  function selectPage(value: Page) { setPage(value); setMobileOpen(false) }

  let content
  if (page === 'Overview') content = <Overview revision={revision} onOpenAlerts={() => selectPage('Cluster alerts')} onOpenDisclosures={() => selectPage('Disclosure feed')} />
  else if (page === 'Cluster alerts') content = <AlertsPage revision={revision} />
  else if (page === 'Disclosure feed') content = <DisclosuresPage revision={revision} />
  else if (page === 'Company identity') content = <IdentityPage revision={revision} onChanged={refresh} />
  else if (page === 'Match review') content = <MatchReviewPage revision={revision} onChanged={refresh} />
  else content = <ImportsPage revision={revision} onImported={refresh} />

  return <main className="dashboard-shell">
    <button className="mobile-menu-toggle" onClick={() => setMobileOpen((value) => !value)} aria-label={mobileOpen ? 'Close navigation' : 'Open navigation'}>{mobileOpen ? <X size={20} /> : <Menu size={20} />}</button>
    {mobileOpen && <button className="mobile-sidebar-scrim" onClick={() => setMobileOpen(false)} aria-label="Close menu" />}
    <aside className={`dashboard-sidebar ${mobileOpen ? 'sidebar-open' : ''}`}>
      <button className="dashboard-brand" onClick={onHome}><span className="brand-icon"><Radar size={19} /></span><span>INSIDER<span>RADAR</span></span></button>
      <div className="sidebar-profile"><div className="profile-avatar">IR</div><div><strong>Local workspace</strong><span>Personal research</span></div><span className="local-indicator" title="Running locally" /></div>
      <div className="sidebar-label">WORKSPACE</div>
      <nav className="dashboard-nav" aria-label="Radar sections">{nav.map(({ label, icon: Icon }) => <button key={label} className={page === label ? 'nav-active' : ''} onClick={() => selectPage(label)}><Icon size={17} strokeWidth={1.8} /><span>{label}</span>{label === 'Cluster alerts' && overview && <small>{overview.alerts}</small>}</button>)}</nav>
      <div className="sidebar-bottom"><div className="local-privacy-card"><ShieldCheck size={15} /><div><strong>Local & private</strong><span>Data stays on this device</span></div></div><button className="back-home-button" onClick={onHome}><ArrowLeft size={15} /> Back to welcome</button><span className="sidebar-version"><Database size={12} /> SQLite · local database</span></div>
    </aside>
    <section className="dashboard-main">
      <header className="dashboard-topbar"><div className="breadcrumb"><span>INSIDER RADAR</span><span>/</span><strong>{page.toUpperCase()}</strong></div><div className="topbar-right"><span className="local-status"><i /> LOCAL DATA</span><button className="topbar-search" onClick={() => selectPage('Disclosure feed')}><Search size={15} /><span>Search records</span><kbd>⌘ K</kbd></button><div className="topbar-avatar">IR</div></div></header>
      <div className="dashboard-content" key={page}><motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.28 }}>{content}</motion.div>{error && <span className="topbar-error">{error}</span>}</div>
      <footer className="dashboard-footer"><span><ShieldCheck size={13} /> Local research workspace</span><span>Signals are review leads, not findings of misconduct.</span></footer>
    </section>
  </main>
}
