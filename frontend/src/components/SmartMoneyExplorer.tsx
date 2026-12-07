import { useEffect, useMemo, useState } from 'react';
import { ArrowDownRight, ArrowUpRight, Radar, RefreshCw, Search, Sparkles } from 'lucide-react';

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
type Payload = { generatedAt?: string; comparisonCount: number; changeCount: number; changes: ChangeRow[] };
type StockSignal = {
  isin: string; name: string; added: number; exited: number; increased: number; decreased: number;
  netValue: number; netWeight: number; funds: Set<string>; latest: string;
};

const money = (value: number) => value.toLocaleString('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });
const number = (value: number) => value.toLocaleString('en-IN', { maximumFractionDigits: 2 });

export default function SmartMoneyExplorer() {
  const [payload, setPayload] = useState<Payload | null>(null);
  const [query, setQuery] = useState('');
  const [direction, setDirection] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true); setError('');
    try {
      const response = await fetch(import.meta.env.BASE_URL + 'data/historical-stock-changes.json?t=' + Date.now());
      if (!response.ok) throw new Error('Smart Money data is not available yet.');
      const next = await response.json() as Payload;
      if (!Array.isArray(next.changes)) throw new Error('Smart Money dataset has an invalid format.');
      setPayload(next);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to load Smart Money data.');
    } finally { setLoading(false); }
  };
  useEffect(() => { void load(); }, []);

  const signals = useMemo(() => {
    const map = new Map<string, StockSignal>();
    for (const row of payload?.changes ?? []) {
      let item = map.get(row.isin);
      if (!item) {
        item = { isin: row.isin, name: row.securityName, added: 0, exited: 0, increased: 0, decreased: 0,
          netValue: 0, netWeight: 0, funds: new Set<string>(), latest: row.toAsOf };
        map.set(row.isin, item);
      }
      item.funds.add(row.schemeName);
      item.latest = row.toAsOf > item.latest ? row.toAsOf : item.latest;
      const oldValue = row.previous.marketValue ?? 0;
      const newValue = row.current.marketValue ?? 0;
      const oldWeight = row.previous.weightPercent ?? 0;
      const newWeight = row.current.weightPercent ?? 0;
      if (row.changeType === 'added') item.added += 1;
      if (row.changeType === 'exited') item.exited += 1;
      if (row.changeType === 'changed' && newValue > oldValue) item.increased += 1;
      if (row.changeType === 'changed' && newValue < oldValue) item.decreased += 1;
      item.netValue += newValue - oldValue;
      item.netWeight += newWeight - oldWeight;
    }
    return [...map.values()].map(item => ({ ...item, fundCount: item.funds.size }))
      .sort((a, b) => b.netValue - a.netValue);
  }, [payload]);

  const filtered = signals.filter(item => {
    const term = query.trim().toLowerCase();
    const matches = !term || item.name.toLowerCase().includes(term) || item.isin.toLowerCase().includes(term);
    const flow = direction === 'all' || (direction === 'accumulation' && item.netValue > 0) ||
      (direction === 'distribution' && item.netValue < 0);
    return matches && flow;
  });
  const accumulations = signals.filter(item => item.netValue > 0);
  const distributions = signals.filter(item => item.netValue < 0);
  const newEntries = signals.filter(item => item.added > 0);

  return (
    <section className="panel smart-money-panel" id="smart-money">
      <div className="panel-head">
        <div>
          <div className="eyebrow"><Radar size={13} /> INSTITUTIONAL OWNERSHIP TRACKER</div>
          <h3>Smart Money flows</h3>
          <p>Track mutual-fund accumulation, distribution, new entries and exits from consecutive monthly portfolio disclosures.</p>
        </div>
        <button type="button" className="filters" onClick={() => void load()} aria-label="Refresh Smart Money data"><RefreshCw size={15} /> Refresh</button>
      </div>

      {loading && <p>Calculating institutional ownership signals…</p>}
      {error && !loading && <p className="empty">{error}</p>}
      {!loading && !error && payload && payload.comparisonCount === 0 && (
        <div className="smart-empty">
          <Sparkles size={22} />
          <div><b>Smart Money signals will appear after the next monthly comparison</b>
            <p>FundScope has archived portfolio snapshots, but needs two consecutive monthly disclosures for the same scheme before it can identify genuine accumulation, distribution, additions or exits. No signals are fabricated from a single snapshot.</p>
          </div>
        </div>
      )}
      {!loading && !error && payload && payload.comparisonCount > 0 && (
        <>
          <div className="smart-summary">
            <article><small>ACCUMULATION</small><strong className="up">{accumulations.length}</strong><span>Stocks with net value increase</span></article>
            <article><small>DISTRIBUTION</small><strong className="down">{distributions.length}</strong><span>Stocks with net value decrease</span></article>
            <article><small>NEW FUND ENTRIES</small><strong>{newEntries.length}</strong><span>Stocks newly added by schemes</span></article>
            <article><small>SCHEME COMPARISONS</small><strong>{number(payload.comparisonCount)}</strong><span>Consecutive monthly comparisons</span></article>
          </div>
          <div className="smart-toolbar">
            <div className="search-input"><Search size={15} /><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search stock or ISIN…" /></div>
            <select value={direction} onChange={e => setDirection(e.target.value)} aria-label="Filter Smart Money direction">
              <option value="all">All flows</option><option value="accumulation">Accumulation</option><option value="distribution">Distribution</option>
            </select>
          </div>
          <div className="table-wrap">
            <table><thead><tr><th>STOCK</th><th>FUNDS TRACKED</th><th>NEW ENTRIES</th><th>EXITS</th><th>NET VALUE CHANGE</th><th>WEIGHT CHANGE</th><th>AS OF</th></tr></thead>
              <tbody>{filtered.map(item => <tr key={item.isin}>
                <td><b>{item.name}</b><small>{item.isin}</small></td>
                <td>{item.fundCount}</td><td className="up">{item.added}</td><td className="down">{item.exited}</td>
                <td className={item.netValue >= 0 ? 'up' : 'down'}>{item.netValue >= 0 ? <ArrowUpRight size={12} /> : <ArrowDownRight size={12} />} {money(item.netValue)}</td>
                <td className={item.netWeight >= 0 ? 'up' : 'down'}>{item.netWeight >= 0 ? '+' : ''}{number(item.netWeight)} pp</td>
                <td>{item.latest}</td>
              </tr>)}</tbody>
            </table>
            {filtered.length === 0 && <p className="empty">No stocks match this filter.</p>}
          </div>
          <footer>Signals are aggregated from disclosed scheme holdings. Net value change is the sum of reported market-value differences, not estimated investor inflows or fund-manager trades.</footer>
        </>
      )}
    </section>
  );
}
