import { useEffect, useState } from 'react'
import { ArrowRight, ArrowUpRight, BadgeCheck, FileSearch, MoveUpRight, ShieldCheck } from 'lucide-react'
import { motion } from 'motion/react'
import { api } from '../lib/api'
import type { Alert, Disclosure, Overview as OverviewData } from '../lib/types'

export default function Overview({ revision, onOpenAlerts, onOpenDisclosures }: { revision: number; onOpenAlerts: () => void; onOpenDisclosures: () => void }) {
  const [data, setData] = useState<OverviewData | null>(null)
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [recent, setRecent] = useState<Disclosure[]>([])
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([api.overview(), api.alerts('', 0, 6), api.recent()])
      .then(([summary, alertPage, records]) => {
        setData(summary)
        setAlerts(alertPage.records)
        setRecent(records.records)
        setError('')
      })
      .catch((reason: Error) => setError(reason.message))
  }, [revision])

  if (error) return <div className="service-error"><strong>Can’t reach your local data.</strong><p>{error}</p><code>PYTHONPATH=src .venv/bin/uvicorn insider_radar.api:app --host 127.0.0.1 --port 8000</code></div>

  return (
    <div className="page-stack">
      <section className="welcome-row">
        <div><p className="page-eyebrow">YOUR LOCAL WORKSPACE</p><h1>Good to have you here.</h1><p className="page-subtitle">A source-backed view of the insider disclosures you’ve collected.</p></div>
        <div className="welcome-mark"><span>IR</span><div className="welcome-sweep" /></div>
      </section>

      <section className="stat-grid" aria-label="Database summary">
        {[
          { label: 'Disclosures stored', value: data?.stats.records, icon: FileSearch, accent: 'blue' },
          { label: 'Companies represented', value: data?.stats.companies, icon: BadgeCheck, accent: 'aqua' },
          { label: 'Latest cluster leads', value: data?.alerts, icon: MoveUpRight, accent: 'coral' },
        ].map((item, index) => (
          <motion.article className={`stat-card stat-${item.accent}`} key={item.label} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: index * 0.06 }}>
            <div className="stat-card-top"><span>{item.label}</span><item.icon size={18} strokeWidth={1.8} /></div>
            <strong>{item.value === undefined ? '—' : item.value.toLocaleString()}</strong>
            <span className="stat-note">From imported and synced records</span>
          </motion.article>
        ))}
      </section>

      <section className="surface-panel activity-panel" aria-label="Monthly disclosure activity">
        <div className="panel-heading"><div><p className="page-eyebrow">DISCLOSURE HISTORY</p><h2>Activity in your imported data</h2></div><span className="activity-legend"><i className="legend-buy" /> Buys <i className="legend-sell" /> Sells <i className="legend-other" /> Other</span></div>
        {data?.activity.length ? <div className="activity-chart" role="img" aria-label={`Monthly disclosure counts for the last 12 months of available records. Latest trade date ${data.activity_latest_date || 'unknown'}`}>
          {data.activity.map((month) => {
            const peak = Math.max(1, ...data.activity.map((item) => item.total))
            const label = new Date(`${month.month}-01T00:00:00`).toLocaleDateString('en-IN', { month: 'short', year: '2-digit' })
            return <div className="activity-month" key={month.month} title={`${label}: ${month.total.toLocaleString()} disclosures`}>
              <span className="activity-total">{month.total ? month.total.toLocaleString() : ''}</span>
              <div className="activity-track" style={{ height: `${Math.max(4, (month.total / peak) * 100)}%` }}>
                <i className="activity-buy" style={{ flexGrow: month.buy }} /><i className="activity-sell" style={{ flexGrow: month.sell }} /><i className="activity-other" style={{ flexGrow: month.other }} />
              </div>
              <span className="activity-label">{label}</span>
            </div>
          })}
        </div> : <p className="quiet-empty activity-empty">Import disclosures to see monthly activity. This chart summarizes the latest 12 months present in your records.</p>}
        <p className="activity-note">Historical imported disclosures · latest trade date {data?.activity_latest_date || 'not available'} · not a live feed</p>
      </section>

      <section className="dashboard-columns">
        <div className="surface-panel alert-overview-panel">
          <div className="panel-heading"><div><p className="page-eyebrow">RECENT REVIEW LEADS</p><h2>Latest clusters</h2></div><button className="text-button" onClick={onOpenAlerts}>All alerts <ArrowRight size={15} /></button></div>
          <div className="data-table-wrap">
            <table className="data-table">
              <thead><tr><th>Company</th><th>Window</th><th>People</th><th>Priority</th></tr></thead>
              <tbody>{alerts.map((alert) => <tr key={alert.company_key}>
                <td><strong>{alert.company_name || 'Unknown company'}</strong><span className="table-secondary">{Object.entries(alert.company_codes).map(([exchange, code]) => `${exchange} ${code}`).join(' · ') || alert.company_key}</span></td>
                <td>{alert.window_start}<span className="table-secondary">to {alert.window_end}</span></td>
                <td>{alert.distinct_people}</td>
                <td><span className={`priority-value ${alert.priority.score >= 70 ? 'priority-high' : ''}`}>{alert.priority.score}<small>/100</small></span></td>
              </tr>)}
              {!alerts.length && <tr><td colSpan={4} className="empty-table">{data ? 'No qualifying clusters in the imported records yet.' : 'Loading clusters…'}</td></tr>}
              </tbody>
            </table>
          </div>
          <div className="panel-footnote"><ShieldCheck size={14} /> Alerts are review leads, not evidence of wrongdoing.</div>
        </div>

        <aside className="side-panels">
          <div className="surface-panel coverage-panel">
            <div className="panel-heading"><div><p className="page-eyebrow">IMPORTED COVERAGE</p><h2>What’s in view</h2></div><span className="coverage-icon"><FileSearch size={17} /></span></div>
            {data?.coverage.length ? data.coverage.map((item) => <div className="coverage-row" key={item.source}>
              <span className={`exchange-mark exchange-${item.source.toLowerCase()}`}>{item.source}</span>
              <div><strong>{item.first_date} <span>—</span> {item.latest_date}</strong><small>{item.records.toLocaleString()} disclosures</small></div>
              <ArrowUpRight size={15} />
            </div>) : <p className="quiet-empty">Import files to see coverage dates here.</p>}
            <p className="panel-footnote">Coverage dates describe your imported data, not live monitoring.</p>
          </div>
          <div className="local-note-panel">
            <div className="note-orbit"><span /></div><div><strong>Private by design.</strong><p>Your database and imported files stay on this computer.</p></div>
          </div>
        </aside>
      </section>

      <section className="surface-panel recent-panel">
        <div className="panel-heading"><div><p className="page-eyebrow">SOURCE ACTIVITY</p><h2>Recent disclosures</h2></div><button className="text-button" onClick={onOpenDisclosures}>Search records <ArrowRight size={15} /></button></div>
        <div className="disclosure-preview-list">
          {recent.map((row) => <article className="disclosure-preview" key={row.record_hash}>
            <span className={`side-symbol side-${row.side || 'other'}`}>{row.side === 'buy' ? 'B' : row.side === 'sell' ? 'S' : '·'}</span>
            <div className="disclosure-preview-main"><strong>{row.person || 'Person not reported'}</strong><span>{row.company || 'Company not reported'} · {row.source}</span></div>
            <span className="preview-date">{row.disclosure_date || row.trade_date || 'Date unknown'}</span>
            <span className={`trade-tag ${row.side || 'other'}`}>{row.side || 'other'}</span>
          </article>)}
          {!recent.length && <p className="quiet-empty">Newly imported records will show here.</p>}
        </div>
      </section>
    </div>
  )
}
