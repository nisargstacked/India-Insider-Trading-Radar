import { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, Check, Link2, Search, X } from 'lucide-react'
import { motion } from 'motion/react'
import { api } from '../lib/api'
import type { Alias, Candidate, Disclosure } from '../lib/types'

export function DisclosuresPage({ revision }: { revision: number }) {
  const [query, setQuery] = useState('')
  const [source, setSource] = useState('')
  const [side, setSide] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [records, setRecords] = useState<Disclosure[]>([])
  const [total, setTotal] = useState(0)
  const [offset, setOffset] = useState(0)
  const [error, setError] = useState('')
  const limit = 50

  useEffect(() => {
    const params = new URLSearchParams({ query, offset: String(offset), limit: String(limit) })
    if (source) params.set('source', source)
    if (side) params.set('side', side)
    if (from) params.set('from_date', from)
    if (to) params.set('to_date', to)
    api.disclosures(params).then((result) => { setRecords(result.records); setTotal(result.total); setError('') }).catch((reason: Error) => setError(reason.message))
  }, [query, source, side, from, to, offset, revision])

  return <div className="page-stack">
    <section className="page-heading-row"><div><p className="page-eyebrow">SEARCHABLE SOURCE RECORDS</p><h1>Disclosure feed</h1><p className="page-subtitle">Search across imported company names, exchange codes, and people.</p></div><div className="feed-mark"><Search size={25} /></div></section>
    <form className="filter-panel" onSubmit={(event) => { event.preventDefault(); setOffset(0) }}>
      <label className="search-field"><Search size={16} /><input value={query} onChange={(event) => { setQuery(event.target.value); setOffset(0) }} placeholder="Company, exchange code, or person" /></label>
      <label><span>Exchange</span><select value={source} onChange={(event) => { setSource(event.target.value); setOffset(0) }}><option value="">All</option><option value="NSE">NSE</option><option value="BSE">BSE</option></select></label>
      <label><span>Side</span><select value={side} onChange={(event) => { setSide(event.target.value); setOffset(0) }}><option value="">All trades</option><option value="buy">Buy</option><option value="sell">Sell</option></select></label>
      <label><span>From</span><input type="date" value={from} onChange={(event) => { setFrom(event.target.value); setOffset(0) }} /></label>
      <label><span>To</span><input type="date" value={to} onChange={(event) => { setTo(event.target.value); setOffset(0) }} /></label>
    </form>
    {error && <p className="inline-error">{error}</p>}
    <div className="results-caption">{total.toLocaleString()} records match these filters</div>
    <div className="surface-panel records-panel"><div className="data-table-wrap"><table className="data-table records-table">
      <thead><tr><th>Disclosure date</th><th>Company</th><th>Person</th><th>Category</th><th>Side / mode</th><th>Shares</th><th>Exchange</th><th>Source</th></tr></thead>
      <tbody>{records.map((row) => <tr key={row.record_hash}>
        <td>{row.disclosure_date || row.trade_date || 'Unknown'}{row.disclosure_time && <span className="table-secondary">{row.disclosure_time}</span>}</td>
        <td><strong>{row.company || 'Unknown'}</strong><span className="table-secondary">{row.company_code || 'Exchange code unavailable'}</span></td>
        <td>{row.person || 'Unknown'}</td><td>{row.category || '—'}</td>
        <td><span className={`trade-tag ${row.side || 'other'}`}>{row.side || 'unknown'}</span><span className="table-secondary">{row.mode || 'Mode unknown'}</span></td>
        <td>{row.quantity?.toLocaleString() || '—'}</td><td>{row.source}</td>
        <td><span className="table-secondary">{row.filename}</span><span className="table-secondary">row {row.source_row}</span></td>
      </tr>)}
      {!records.length && <tr><td colSpan={8} className="empty-table">No disclosures match these filters.</td></tr>}
      </tbody></table></div></div>
    <div className="pagination"><span>{total ? offset + 1 : 0}–{Math.min(offset + limit, total)} of {total.toLocaleString()}</span><div><button className="icon-button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))} aria-label="Previous page"><ArrowLeft size={16} /></button><button className="icon-button" disabled={offset + limit >= total} onClick={() => setOffset(offset + limit)} aria-label="Next page"><ArrowRight size={16} /></button></div></div>
  </div>
}

export function IdentityPage({ revision, onChanged }: { revision: number; onChanged: () => void }) {
  const [query, setQuery] = useState('')
  const [aliases, setAliases] = useState<Alias[]>([])
  const [companies, setCompanies] = useState<{ company_key: string; display_name: string }[]>([])
  const [selected, setSelected] = useState('')
  const [targetQuery, setTargetQuery] = useState('')
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  useEffect(() => {
    api.companies(query).then((data) => { setAliases(data.records); setCompanies(data.companies) }).catch((reason: Error) => setError(reason.message))
  }, [query, revision])
  const targets = companies.filter((item) => !targetQuery || `${item.display_name} ${item.company_key}`.toLowerCase().includes(targetQuery.toLowerCase())).slice(0, 80)

  async function link(alias: Alias) {
    if (!selected) return
    try {
      await api.linkCompany({ source: alias.source, source_code: alias.source_code, target_company_key: selected, display_name: alias.company_name })
      setMessage(`${alias.source} ${alias.source_code} linked. Cluster snapshots were refreshed.`)
      setError(''); onChanged()
    } catch (reason) { setError((reason as Error).message) }
  }

  return <div className="page-stack">
    <section className="page-heading-row"><div><p className="page-eyebrow">LISTING IDENTITY</p><h1>Company identity</h1><p className="page-subtitle">Listings stay separate until there’s enough evidence to connect them.</p></div><div className="identity-mark"><Link2 size={24} /></div></section>
    <div className="identity-guidance"><strong>Link carefully.</strong><span>A manual link changes the canonical company used by existing disclosure rows and alerts.</span></div>
    <label className="identity-search"><Search size={17} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Find a listing by company name, code, or exchange" /></label>
    {error && <p className="inline-error">{error}</p>}{message && <p className="inline-success">{message}</p>}
    <div className="surface-panel records-panel"><div className="table-title-row"><strong>Listings</strong><span>{aliases.length} shown</span></div><div className="data-table-wrap"><table className="data-table"><thead><tr><th>Exchange</th><th>Listing code</th><th>Reported name</th><th>Canonical company</th><th>Match method</th><th>ISIN</th></tr></thead><tbody>
      {aliases.map((alias) => <tr key={`${alias.source}-${alias.source_code}`}><td><span className={`exchange-mark exchange-${alias.source.toLowerCase()}`}>{alias.source}</span></td><td><strong>{alias.source_code}</strong></td><td>{alias.company_name}</td><td className="key-cell">{alias.company_key}</td><td>{alias.link_method}</td><td>{alias.isin || '—'}</td></tr>)}
      {!aliases.length && <tr><td colSpan={6} className="empty-table">No matching listings. Import disclosures first.</td></tr>}
    </tbody></table></div></div>
    {aliases.length > 0 && <div className="surface-panel manual-link-panel"><div><p className="page-eyebrow">MANUAL COMPANY LINK</p><h2>Connect a listing to a company</h2><p>Only do this when you can verify both listings refer to the same company.</p></div><div className="manual-link-controls"><label><span>Choose a listing</span><select value={selected} onChange={(event) => setSelected(event.target.value)}><option value="">Select listing…</option>{aliases.map((alias) => <option key={`${alias.source}-${alias.source_code}`} value={`${alias.source}|${alias.source_code}`}>{alias.source} {alias.source_code} · {alias.company_name}</option>)}</select></label><label><span>Find canonical company</span><input value={targetQuery} onChange={(event) => setTargetQuery(event.target.value)} placeholder="Search company name or key" /></label><label><span>Choose company</span><select value={selected.split('|')[2] || ''} onChange={(event) => setSelected((current) => `${current.split('|')[0] || ''}|${current.split('|')[1] || ''}|${event.target.value}`)}><option value="">Select company…</option>{targets.map((company) => <option value={company.company_key} key={company.company_key}>{company.display_name} · {company.company_key}</option>)}</select></label><button className="button-small" disabled={!selected.split('|')[2]} onClick={() => { const [source, source_code] = selected.split('|'); const alias = aliases.find((item) => item.source === source && item.source_code === source_code); if (alias) void link(alias) }}>Link listing</button></div></div>}
  </div>
}

export function MatchReviewPage({ revision, onChanged }: { revision: number; onChanged: () => void }) {
  const [records, setRecords] = useState<Candidate[]>([])
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  useEffect(() => { api.matches().then((data) => setRecords(data.records)).catch((reason: Error) => setError(reason.message)) }, [revision])
  async function review(item: Candidate, approve: boolean) {
    setBusy(item.pair_key); setError('')
    try { await api.reviewMatch(item.pair_key, approve); setRecords((current) => current.filter((row) => row.pair_key !== item.pair_key)); if (approve) onChanged() }
    catch (reason) { setError((reason as Error).message) } finally { setBusy('') }
  }
  return <div className="page-stack">
    <section className="page-heading-row"><div><p className="page-eyebrow">HUMAN REVIEW REQUIRED</p><h1>Match review</h1><p className="page-subtitle">Name matches are suggestions only. Verify company identity before linking.</p></div><div className="match-mark"><span>↔</span></div></section>
    <div className="identity-guidance"><strong>Nothing merges automatically.</strong><span>Confirm only when you have reliable evidence, such as matching ISIN or exchange filings.</span></div>
    {error && <p className="inline-error">{error}</p>}
    <div className="match-list">{records.map((item, index) => <motion.article className="surface-panel match-card" key={item.pair_key} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(index * 0.025, 0.25) }}>
      <div className="match-pair"><div className="match-company"><span className={`exchange-mark exchange-${item.left_source.toLowerCase()}`}>{item.left_source}</span><strong>{item.left_name}</strong><small>{item.left_code}</small></div><div className="match-link-glyph"><Link2 size={17} /></div><div className="match-company"><span className={`exchange-mark exchange-${item.right_source.toLowerCase()}`}>{item.right_source}</span><strong>{item.right_name}</strong><small>{item.right_code}</small></div></div>
      <div className="match-action-row"><span>Shared normalized name: <b>{item.normalized_name}</b></span><div><button className="button-small button-muted" disabled={busy === item.pair_key} onClick={() => void review(item, false)}><X size={15} /> Reject</button><button className="button-small" disabled={busy === item.pair_key} onClick={() => void review(item, true)}><Check size={15} /> Confirm match</button></div></div>
    </motion.article>)}
    {!records.length && !error && <div className="surface-panel empty-state simple-empty"><Check size={22} /><strong>Review queue is clear</strong><p>Any new exact-name suggestions will appear here after an import.</p></div>}</div>
  </div>
}
