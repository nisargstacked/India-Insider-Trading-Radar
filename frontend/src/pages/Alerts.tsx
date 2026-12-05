import { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, ChevronRight, Search, X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { api } from '../lib/api'
import type { Alert, AlertDetail } from '../lib/types'

function AlertDetailPanel({ item, onClose }: { item: AlertDetail; onClose: () => void }) {
  return <motion.div className="detail-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
    <motion.aside className="detail-panel" initial={{ x: '100%' }} animate={{ x: 0 }} exit={{ x: '100%' }} transition={{ type: 'spring', damping: 29, stiffness: 260 }} aria-label="Alert evidence">
      <div className="detail-top"><div><span className="page-eyebrow">CLUSTER REVIEW</span><h2>{item.company_name || 'Unknown company'}</h2></div><button className="icon-button" aria-label="Close details" onClick={onClose}><X size={18} /></button></div>
      <p className="detail-window">{item.window_start} <span>through</span> {item.window_end}</p>
      <div className="detail-score-row"><div className="score-dial"><strong>{item.priority.score}</strong><small>/ 100</small></div><div><strong>Review priority</strong><p>Rules-based triage, not a probability of misconduct.</p></div></div>
      <div className="score-breakdown">{item.priority.explanations.map((line) => <p key={line}>{line}</p>)}</div>
      <div className="detail-metrics"><div><strong>{item.distinct_people}</strong><span>net buyers</span></div><div><strong>{item.purchase_rows}</strong><span>purchase rows</span></div><div><strong>{item.net_shares.toLocaleString()}</strong><span>net shares</span></div></div>
      <section className="detail-section"><h3>Why this was flagged</h3><p>{item.rule}</p><p className="detail-muted">Prior-year peak: {item.baseline.prior_365d_peak_buyers ?? 'unknown'} net buyers · {item.baseline.available_history_days ?? 0} days of company history.</p></section>
      {item.market && <section className="detail-section"><h3>Market context</h3><p>Price return {item.market.from_date}–{item.market.to_date}: <b>{item.market.stock_return_pct.toFixed(1)}%</b>{item.market.nifty50_return_pct !== null ? ` · NIFTY 50 ${item.market.nifty50_return_pct.toFixed(1)}% · relative ${item.market.relative_return_pct?.toFixed(1)} pp` : ''}</p></section>}
      <section className="detail-section"><h3>Participants</h3><div className="detail-participants">{item.participants.map((person) => <div key={person.name}><span className="person-avatar">{(person.name || '?').slice(0, 1).toUpperCase()}</span><div><strong>{person.name || 'Unknown'}</strong><small>{person.category || 'Category not reported'}</small></div><b>{person.net_shares.toLocaleString()}</b></div>)}</div></section>
      {item.context.length > 0 && <section className="detail-section"><h3>Company context</h3>{item.context.map((entry) => <p className="context-line" key={`${entry.event_date}-${entry.summary}`}><b>{entry.event_date} · {entry.event_type}</b><br />{entry.summary}</p>)}</section>}
      <section className="detail-section"><h3>Disclosure evidence <small>{item.evidence.length}</small></h3><div className="evidence-list">{item.evidence.map((row, index) => <article key={`${row.trade_date}-${row.person_name}-${index}`}><div className={`trade-tag ${row.side}`}>{row.side}</div><div><strong>{row.person_name || 'Unknown person'}</strong><small>{row.trade_date} · {row.quantity.toLocaleString()} shares · {row.mode || 'Mode unknown'}</small><small>{row.source} · {row.filename} · row {row.source_row}</small></div></article>)}</div></section>
    </motion.aside>
  </motion.div>
}

export default function AlertsPage({ revision }: { revision: number }) {
  const [query, setQuery] = useState('')
  const [submitted, setSubmitted] = useState('')
  const [page, setPage] = useState(0)
  const [records, setRecords] = useState<Alert[]>([])
  const [total, setTotal] = useState(0)
  const [detail, setDetail] = useState<AlertDetail | null>(null)
  const [error, setError] = useState('')
  const limit = 25

  useEffect(() => {
    api.alerts(submitted, page * limit, limit).then((response) => {
      setRecords(response.records); setTotal(response.total); setError('')
    }).catch((reason: Error) => setError(reason.message))
  }, [submitted, page, revision])

  async function openDetail(alert: Alert) {
    try { setDetail(await api.alert(alert.company_key)) } catch (reason) { setError((reason as Error).message) }
  }

  return <div className="page-stack">
    <section className="page-heading-row"><div><p className="page-eyebrow">RULE-BASED REVIEW LEADS</p><h1>Cluster alerts</h1><p className="page-subtitle">Three or more people with positive net market purchases in one rolling 30-day window.</p></div><div className="rule-stamp">30 <small>DAY<br />WINDOW</small></div></section>
    <div className="alert-search-bar"><Search size={17} /><input value={query} onChange={(event) => setQuery(event.target.value)} onKeyDown={(event) => event.key === 'Enter' && (setPage(0), setSubmitted(query))} placeholder="Find a company or exchange code" /><button className="button-small" onClick={() => { setPage(0); setSubmitted(query) }}>Search</button></div>
    {error && <p className="inline-error">{error}</p>}
    <div className="alert-results-head"><span>{total.toLocaleString()} companies with latest qualifying clusters</span><span>Review priority is a triage score, not a legal conclusion.</span></div>
    <div className="surface-panel alert-list-panel">
      {records.map((item, index) => <motion.button className="alert-row" key={item.company_key} onClick={() => openDetail(item)} initial={{ opacity: 0, y: 9 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(index * 0.025, 0.24) }}>
        <span className="alert-company-monogram">{(item.company_name || '??').slice(0, 2).toUpperCase()}</span>
        <span className="alert-company-copy"><strong>{item.company_name || 'Unknown company'}</strong><small>{Object.entries(item.company_codes).map(([exchange, code]) => `${exchange} ${code}`).join(' · ') || item.company_key}</small></span>
        <span className="alert-range"><strong>{item.window_start}</strong><small>to {item.window_end}</small></span>
        <span className="alert-count"><strong>{item.distinct_people}</strong><small>people</small></span>
        <span className="priority-pill"><strong>{item.priority.score}</strong><small>/100</small></span><ChevronRight size={17} className="row-chevron" />
      </motion.button>)}
      {!records.length && !error && <div className="empty-state"><span className="empty-orbit"><i /></span><strong>No matching clusters</strong><p>Try a shorter company name or import more disclosure records.</p></div>}
    </div>
    <div className="pagination"><span>Showing {total ? page * limit + 1 : 0}–{Math.min((page + 1) * limit, total)} of {total.toLocaleString()}</span><div><button className="icon-button" disabled={page === 0} onClick={() => setPage((value) => value - 1)} aria-label="Previous page"><ArrowLeft size={16} /></button><span>{page + 1}</span><button className="icon-button" disabled={(page + 1) * limit >= total} onClick={() => setPage((value) => value + 1)} aria-label="Next page"><ArrowRight size={16} /></button></div></div>
    <AnimatePresence>{detail && <AlertDetailPanel item={detail} onClose={() => setDetail(null)} />}</AnimatePresence>
  </div>
}
