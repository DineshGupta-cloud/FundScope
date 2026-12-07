import { useEffect, useMemo, useState } from 'react';
import { Search, RefreshCw } from 'lucide-react';

type ChangeRow = {
  amc: string;
  schemeCode: string;
  schemeName: string;
  isin: string;
  securityName: string;
  changeType: 'added' | 'exited' | 'changed';
  fromAsOf: string;
  toAsOf: string;
  previous: { quantity: number | null; marketValue: number | null; weightPercent: number | null };
  current: { quantity: number | null; marketValue: number | null; weightPercent: number | null };
};

type ChangePayload = {
  comparisonCount: number;
  changeCount: number;
  addedCount: number;
  exitedCount: number;
  changedCount: number;
  changes: ChangeRow[];
};

const fmt = (value: number | null) => value == null
  ? '—'
  : value.toLocaleString('en-IN', { maximumFractionDigits: 2 });

export default function HistoricalHoldingsExplorer() {
  const [payload, setPayload] = useState<ChangePayload | null>(null);
  const [query, setQuery] = useState('');
  const [kind, setKind] = useState('all');
  const [amc, setAmc] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const url = import.meta.env.BASE_URL + 'data/historical-stock-changes.json?t=' + Date.now();
      const response = await fetch(url);
      if (response.status === 404) {
        setPayload(null);
        return;
      }
      if (!response.ok) throw new Error('Unable to load historical holdings data.');
      const next = await response.json() as ChangePayload;
      if (!Array.isArray(next.changes)) throw new Error('Historical changes file has an invalid format.');
      setPayload(next);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to load historical holdings data.');
      setPayload(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { void load(); }, []);

  const amcs = useMemo(() => [...new Set((payload?.changes ?? []).map(row => row.amc))].sort(), [payload]);
  const rows = useMemo(() => {
    const term = query.trim().toLowerCase();
    return (payload?.changes ?? []).filter(row =>
      (kind === 'all' || row.changeType === kind) &&
      (amc === 'all' || row.amc === amc) &&
      (!term || row.securityName.toLowerCase().includes(term) ||
        row.isin.toLowerCase().includes(term) || row.schemeName.toLowerCase().includes(term))
    );
  }, [payload, query, kind, amc]);

  return (
    <section className="panel" style={{ marginTop: 24 }}>
      <div className="panel-head">
        <div>
          <div className="eyebrow">MONTH-ON-MONTH DISCLOSURES</div>
          <h3>Historical stock holding changes</h3>
          <p>See which schemes added, exited or changed a listed-equity position.</p>
        </div>
        <button type="button" className="filters" onClick={() => void load()} aria-label="Refresh historical changes">
          <RefreshCw size={16} /> Refresh
        </button>
      </div>

      {loading && <p>Loading historical changes…</p>}
      {error && !loading && <p className="empty">{error}</p>}
      {!loading && !error && !payload && (
        <p className="empty">
          Historical comparisons are not available yet. FundScope has archived the first monthly snapshot for each AMC.
          Add the next consecutive monthly disclosure to calculate genuine additions, exits and position changes.
        </p>
      )}
      {payload && !loading && (
        <>
          <div className="metrics" style={{ margin: '16px 0' }}>
            <article className="metric"><small>SCHEME COMPARISONS</small><strong>{payload.comparisonCount.toLocaleString('en-IN')}</strong></article>
            <article className="metric"><small>ADDED</small><strong>{payload.addedCount.toLocaleString('en-IN')}</strong></article>
            <article className="metric"><small>EXITED</small><strong>{payload.exitedCount.toLocaleString('en-IN')}</strong></article>
            <article className="metric"><small>POSITION CHANGES</small><strong>{payload.changedCount.toLocaleString('en-IN')}</strong></article>
          </div>
          <div className="filters" style={{ display: 'flex', flexWrap: 'wrap', gap: 8, margin: '14px 0' }}>
            {['all', 'added', 'exited', 'changed'].map(value => (
              <button type="button" key={value} className={kind === value ? 'chosen' : ''} onClick={() => setKind(value)}>
                {value === 'all' ? 'All changes' : value[0].toUpperCase() + value.slice(1)}
              </button>
            ))}
            <select aria-label="Filter by AMC" value={amc} onChange={event => setAmc(event.target.value)}>
              <option value="all">All AMCs</option>
              {amcs.map(name => <option key={name} value={name}>{name}</option>)}
            </select>
          </div>
          <div style={{ display: 'flex', gap: 10, alignItems: 'center', margin: '14px 0' }}>
            <Search size={18} />
            <input aria-label="Search historical changes" value={query} onChange={event => setQuery(event.target.value)}
              placeholder="Search stock, ISIN or scheme…" style={{ width: '100%', boxSizing: 'border-box' }} />
          </div>
          <div className="table-wrap">
            <table>
              <thead><tr><th>STOCK</th><th>FUND / AMC</th><th>CHANGE</th><th>PREVIOUS WEIGHT</th><th>CURRENT WEIGHT</th><th>PERIOD</th></tr></thead>
              <tbody>
                {rows.map((row, index) => (
                  <tr key={row.amc + row.schemeCode + row.isin + row.fromAsOf + index}>
                    <td><b>{row.securityName}</b><small>{row.isin}</small></td>
                    <td><b>{row.schemeName}</b><small>{row.amc}</small></td>
                    <td><span className="tag">{row.changeType.toUpperCase()}</span></td>
                    <td>{row.previous.weightPercent == null ? '—' : fmt(row.previous.weightPercent) + '%'}</td>
                    <td>{row.current.weightPercent == null ? '—' : fmt(row.current.weightPercent) + '%'}</td>
                    <td>{row.fromAsOf} → {row.toAsOf}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {rows.length === 0 && <p className="empty">No changes match these filters.</p>}
          </div>
          <footer>Showing {rows.length.toLocaleString('en-IN')} of {payload.changeCount.toLocaleString('en-IN')} changes · Only consecutive monthly snapshots are compared</footer>
        </>
      )}
    </section>
  );
}
