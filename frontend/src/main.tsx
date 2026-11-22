import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Filters, getJson, type Queue, type Summary, type TicketPage, type ImportHistory, type SnapshotHistory } from './api';
import './styles.css';

function isoDate(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function initialFilters(): Filters {
  const end = new Date();
  const start = new Date(end);
  start.setDate(start.getDate() - 89);
  return { start: isoDate(start), end: isoDate(end), queue: 'all' };
}

const queues: Queue[] = ['all', 'commercial', 'support', 'billing'];
const queueLabels: Record<Queue, string> = { all: 'All teams', commercial: 'Commercial', support: 'Support', billing: 'Billing' };

function Trend({ data, field }: { data: Summary['daily']; field: 'opened' | 'resolved' }) {
  const points = useMemo(() => {
    if (!data.length) return '';
    const max = Math.max(1, ...data.map((day) => day[field]));
    const steps = Math.max(1, data.length - 1);
    return data.map((point, i) => `${(i / steps) * 100},${95 - (point[field] / max) * 85}`).join(' ');
  }, [data, field]);
  return <div className="trend">
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label={`${field === 'opened' ? 'Opened' : 'Resolved'} ticket volume by day`}>
      <polyline points={points} fill="none" stroke="currentColor" strokeWidth="1.3" vectorEffect="non-scaling-stroke" />
    </svg>
    <span className="muted">{data.length} days with records</span>
  </div>;
}

function Metric({ label, value, sub }: { label: string; value: string | number; sub: string }) {
  return <section className="metric"><p className="eyebrow">{label}</p><strong>{value}</strong><p className="muted">{sub}</p></section>;
}

function App() {
  const [filters, setFilters] = useState<Filters>(initialFilters);
  const [page, setPage] = useState(0);
  const [trendField, setTrendField] = useState<'opened' | 'resolved'>('opened');
  const [summary, setSummary] = useState<Summary | null>(null);
  const [tickets, setTickets] = useState<TicketPage | null>(null);
  const [imports, setImports] = useState<ImportHistory | null>(null);
  const [snapshots, setSnapshots] = useState<SnapshotHistory | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError('');
    setSummary(null);
    setTickets(null);
    Promise.all([
      getJson<Summary>('/api/overview', filters, {}, controller.signal),
      getJson<TicketPage>('/api/tickets', filters, { limit: '15', offset: String(page * 15) }, controller.signal),
      getJson<ImportHistory>('/api/imports', filters, {}, controller.signal),
      getJson<SnapshotHistory>('/api/snapshots', filters, {}, controller.signal),
    ])
      .then(([nextSummary, nextTickets, nextImports, nextSnapshots]) => {
        setSummary(nextSummary); setTickets(nextTickets);
        setImports(nextImports); setSnapshots(nextSnapshots);
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;
        setError(reason instanceof Error ? reason.message : 'Unexpected loading error');
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [filters, page]);

  function changeFilter<K extends keyof Filters>(key: K, value: Filters[K]) {
    setPage(0);
    setFilters((current) => ({ ...current, [key]: value }));
  }
  const data = summary?.totals;
  return <div className="app-shell">
    <header className="site-header">
      <div className="brand">OPERATIONS <span>/ RA</span></div>
      <p>Independent analytics demonstration</p>
    </header>
    <main>
      <div className="intro"><div><p className="eyebrow">DATASET 01 / OPERATIONAL SERVICE DESK</p>
        <h1>Know what's happening.<br /><em>Know what it means.</em></h1>
        <p className="lead">A view of volume, response times and exceptions, with definitions you can verify against the data.</p>
      </div><span className="demo-tag">SYNTHETIC DATA</span></div>
      <form className="filters" onSubmit={(event) => event.preventDefault()} aria-label="Filter metrics">
        <label>Start date<input type="date" value={filters.start} max={filters.end} onChange={(e) => changeFilter('start', e.target.value)} /></label>
        <label>End date<input type="date" value={filters.end} min={filters.start} onChange={(e) => changeFilter('end', e.target.value)} /></label>
        <label>Team<select value={filters.queue} onChange={(e) => changeFilter('queue', e.target.value as Queue)}>
          {queues.map((item) => <option key={item} value={item}>{queueLabels[item]}</option>)}
        </select></label>
      </form>
      {error && <div role="alert" className="error">{error}. Start the API and verify the database has been seeded.</div>}
      {loading && <p role="status" className="muted">Updating indicators…</p>}
      {!loading && summary && data && <>
        <div className="metrics">
          <Metric label="Tickets" value={data.tickets} sub="Created in selected period" />
          <Metric label="Open" value={data.open} sub="Current status: open" />
          <Metric label="Resolved" value={data.resolved} sub="Current status: resolved" />
          <Metric label="Response SLA" value={data.sla_percent === null ? 'N/A' : `${data.sla_percent}%`} sub={`${data.within_sla} of ${data.eligible_sla} eligible tickets`} />
        </div>
        <div className="content-grid">
          <section className="panel"><div className="panel-heading"><div><p className="eyebrow">01 / ACTIVITY</p><h2>Daily activity</h2></div>
            <div className="trend-modes" aria-label="Choose activity metric">
              <button type="button" aria-pressed={trendField === 'opened'} onClick={() => setTrendField('opened')}>Opened</button>
              <button type="button" aria-pressed={trendField === 'resolved'} onClick={() => setTrendField('resolved')}>Resolved</button>
            </div></div><Trend data={summary.daily} field={trendField} /></section>
          <section className="panel"><p className="eyebrow">02 / DATA QUALITY</p><h2>Check the source</h2>
            <dl className="quality"><div><dt>Unassigned tickets</dt><dd>{summary.quality.unassigned}</dd></div>
              <div><dt>Missing first response</dt><dd>{summary.quality.missing_response}</dd></div>
              <div><dt>Rejected import records</dt><dd>{summary.quality.rejected_on_ingest}</dd></div>
              <div><dt>Duplicate import records</dt><dd>{summary.quality.duplicates_on_ingest}</dd></div></dl>
            <p className="muted">Data generated: {summary.source?.updated_at.slice(0, 10) ?? 'Unknown'}</p></section>
        </div>
        <section className="panel"><p className="eyebrow">03 / DISTRIBUTION</p><h2>By team</h2>
          <div className="queue-list">{summary.by_queue.map((row) => <div key={row.queue} className="queue-row">
            <span>{row.queue}</span><div className="bar-track"><div style={{ width: `${(row.tickets / Math.max(1, data.tickets)) * 100}%` }} /></div><strong>{row.tickets}</strong></div>)}</div></section>
        <section className="panel"><div className="panel-heading"><div><p className="eyebrow">04 / SOURCE RECORDS</p><h2>Tickets</h2></div><span>{tickets?.total ?? 0} records</span></div>
          <div className="table-scroll"><table><thead><tr><th>Ticket</th><th>Opened</th><th>Team</th><th>Status</th><th>Owner</th></tr></thead><tbody>
            {tickets?.items.map((ticket) => <tr key={ticket.id}><td>{ticket.id}</td><td>{ticket.opened_at.slice(0, 10)}</td><td>{ticket.queue}</td><td>{ticket.status}</td><td>{ticket.assignee ?? 'Unassigned'}</td></tr>)}
          </tbody></table></div>
          <div className="pager"><button disabled={page === 0} onClick={() => setPage((n) => n - 1)}>Previous</button>
            <span>Page {page + 1}</span><button disabled={(page + 1) * 15 >= (tickets?.total ?? 0)} onClick={() => setPage((n) => n + 1)}>Next</button></div>
        </section>
        <section className="panel"><p className="eyebrow">05 / DATA LINEAGE</p><h2>Import history</h2>
          <div className="table-scroll"><table><thead><tr><th>Source</th><th>Imported</th>
            <th>Accepted</th><th>Rejected</th><th>Duplicates</th><th>SHA-256</th></tr></thead><tbody>
            {imports?.items.map((item) => <tr key={item.id}><td>{item.source}</td>
              <td>{item.updated_at.slice(0, 19)}</td><td>{item.accepted_count}</td>
              <td>{item.rejected_count}</td><td>{item.duplicate_count}</td>
              <td><code title={item.sha256}>{item.sha256.slice(0, 12)}…</code></td></tr>)}
            </tbody></table></div>
        </section>
        <section className="panel"><p className="eyebrow">06 / HISTORICAL EVIDENCE</p>
          <h2>Recorded metric snapshots</h2>
          <p className="muted">Captured by an explicit maintenance command. Historical values are never recomputed from current ticket status.</p>
          <div className="table-scroll"><table><thead><tr><th>Recorded</th><th>Period</th>
            <th>Team</th><th>Import</th><th>Fingerprint</th></tr></thead><tbody>
            {snapshots?.items.map((item) => <tr key={item.id}><td>{item.recorded_at.slice(0, 19)}</td>
              <td>{item.period_start} – {item.period_end}</td><td>{item.queue}</td>
              <td>#{item.ingestion_id}</td><td><code title={item.payload_sha256}>{item.payload_sha256.slice(0, 12)}…</code></td>
            </tr>)}</tbody></table></div>
          {!snapshots?.items.length && <p className="muted">No snapshots recorded yet.</p>}
        </section>
        <p className="method">Trend: opened on its opening day, resolved on its actual resolution day. SLA denominator: tickets with recorded first response or a due time that has passed. Missing responses past their due date count as failures. Metric definitions and the query design are documented in <code>docs/decisions.md</code>.</p>
      </>}
    </main>
    <footer>RA / Operations Dashboard · No real customer data</footer>
  </div>;
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
