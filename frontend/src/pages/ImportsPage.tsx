import { useEffect, useState } from 'react'
import { ArrowDownToLine, CheckCircle2, CloudDownload, FileUp, RefreshCw, ShieldCheck } from 'lucide-react'
import { api } from '../lib/api'

function FileCard({ title, detail, accept, endpoint, onImported }: { title: string; detail: string; accept: string; endpoint: string; onImported: () => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  async function upload() {
    if (!file) return
    setBusy(true); setMessage(''); setError('')
    try {
      const result = await api.upload(endpoint, file)
      setMessage(`${String(result.added ?? 0)} added · ${String(result.duplicates ?? 0)} duplicates · ${String(result.invalid ?? 0)} invalid`)
      onImported()
    } catch (reason) { setError((reason as Error).message) } finally { setBusy(false) }
  }
  return <article className="import-card">
    <div className="import-card-icon"><FileUp size={19} /></div><div className="import-card-copy"><strong>{title}</strong><p>{detail}</p></div>
    <label className="file-pick"><input type="file" accept={accept} onChange={(event) => { setFile(event.target.files?.[0] || null); setMessage(''); setError('') }} /><span>{file ? file.name : 'Choose CSV'}</span><ArrowDownToLine size={14} /></label>
    <button className="button-small" disabled={!file || busy} onClick={() => void upload()}>{busy ? 'Importing…' : 'Import file'}</button>
    {message && <span className="import-success"><CheckCircle2 size={14} /> {message}</span>}{error && <span className="inline-error">{error}</span>}
  </article>
}

export default function ImportsPage({ revision, onImported }: { revision: number; onImported: () => void }) {
  const [days, setDays] = useState(14)
  const [keyConfigured, setKeyConfigured] = useState(false)
  const [history, setHistory] = useState<Record<string, unknown>[]>([])
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    api.imports().then((data) => setHistory(data.records)).catch(() => undefined)
    fetch('/api/health').then((response) => response.json()).then((data) => setKeyConfigured(Boolean(data.dalalos_configured))).catch(() => undefined)
  }, [revision])

  async function sync() {
    setBusy(true); setMessage(''); setError('')
    try {
      const result = await api.syncDalalOS(days)
      setMessage(result.status === 'already imported' ? 'This exact response was already imported.' : `Fetched ${String(result.from_date)} to ${String(result.to_date)} · ${String(result.added)} new · ${String(result.duplicates)} duplicates · ${String(result.invalid)} invalid`)
      onImported()
      api.imports().then((data) => setHistory(data.records))
    } catch (reason) { setError((reason as Error).message) } finally { setBusy(false) }
  }

  return <div className="page-stack">
    <section className="page-heading-row"><div><p className="page-eyebrow">LOCAL DATA WORKFLOW</p><h1>Import & sync</h1><p className="page-subtitle">Bring new filings and optional market context into your local database.</p></div><div className="import-mark"><FileUp size={23} /></div></section>
    <div className="local-privacy-strip"><ShieldCheck size={17} /><span>Files are processed locally and archived with source-row provenance.</span></div>

    <section className="sync-panel">
      <div className="sync-visual"><div className="sync-orbit orbit-a" /><div className="sync-orbit orbit-b" /><CloudDownload size={25} /></div>
      <div className="sync-copy"><p className="page-eyebrow">DALALOS / BSE INSIDER TRADES</p><h2>Skip the CSV for recent BSE records.</h2><p>Fetch a trade-date window directly into this computer’s database. BSE listings only; NSE-only listings are not included.</p>
        <div className="sync-controls"><label><span>Window</span><select value={days} onChange={(event) => setDays(Number(event.target.value))}><option value={7}>Past 7 days</option><option value={14}>Past 14 days</option><option value={30}>Past 30 days</option><option value={90}>Past 90 days</option><option value={365}>Past 365 days</option></select></label><button className="button-primary button-dark" onClick={() => void sync()} disabled={busy || !keyConfigured}>{busy ? <><RefreshCw size={16} className="spin-icon" /> Fetching…</> : <><CloudDownload size={16} /> Fetch BSE disclosures</>}</button></div>
        {!keyConfigured && <small className="config-note">Add DALALOS_API_KEY to the local .env file, then restart the API service.</small>}
        {message && <p className="inline-success">{message}</p>}{error && <p className="inline-error">{error}</p>}
      </div>
      <div className="sync-side-note"><strong>Coverage note</strong><p>DalalOS returns up to one year per request. If its response is truncated, the app will refuse partial import.</p><span>REST plan and quota limits may apply.</span></div>
    </section>

    <section><div className="subsection-heading"><div><p className="page-eyebrow">FILE IMPORTS</p><h2>Upload a CSV</h2></div><span>Nothing leaves your computer.</span></div><div className="import-grid">
      <FileCard title="NSE / BSE disclosures" detail="Exchange disclosure export. The app identifies the format from its headers." accept=".csv,text/csv" endpoint="/import/disclosures" onImported={onImported} />
      <FileCard title="Company events" detail="Columns: exchange, company_code, event_date, event_type, summary; source_url optional." accept=".csv,text/csv" endpoint="/import/context" onImported={onImported} />
      <FileCard title="Daily market prices" detail="Columns: exchange, company_code, trade_date, close; nifty50_close optional." accept=".csv,text/csv" endpoint="/import/prices" onImported={onImported} />
    </div></section>

    <section className="surface-panel import-history"><div className="panel-heading"><div><p className="page-eyebrow">PROVENANCE LOG</p><h2>Import history</h2></div><span>{history.length} runs</span></div><div className="data-table-wrap"><table className="data-table"><thead><tr><th>Source</th><th>File / run</th><th>Imported</th><th>Rows</th><th>New</th><th>Duplicates</th></tr></thead><tbody>{history.map((item, index) => <tr key={`${item.imported_at}-${index}`}><td>{String(item.source)}</td><td>{String(item.filename)}</td><td>{String(item.imported_at)}</td><td>{String(item.total_rows)}</td><td>{String(item.added_rows)}</td><td>{String(item.duplicate_rows)}</td></tr>)}{!history.length && <tr><td colSpan={6} className="empty-table">No import history yet.</td></tr>}</tbody></table></div></section>
  </div>
}
