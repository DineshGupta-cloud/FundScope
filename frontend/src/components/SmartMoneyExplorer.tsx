import { useEffect, useMemo, useState } from 'react';
import { ArrowDownRight, ArrowUpRight, Building2, RefreshCw, Search, Sparkles, TrendingUp, Wallet } from 'lucide-react';

type FundPosition = {
  amc?: string; schemeCode?: string; schemeName: string; quantity: number | null;
  marketValue: number | null; weightPercent: number | null; asOf?: string | null; sourceUrl?: string | null;
};
type StockRecord = { isin: string; securityName: string; fundCount: number; funds: FundPosition[] };
type IndexPayload = { generatedAt: string; stockCount: number; fundHoldingCount: number; sources: { file: string; amc?: string; asOf?: string | null }[]; stocks: StockRecord[] };
type ChangeRow = {
  amc: string; schemeCode: string; schemeName: string; isin: string; securityName: string;
  changeType: 'added' | 'exited' | 'changed'; fromAsOf: string; toAsOf: string;
  previous: { quantity: number | null; marketValue: number | null; weightPercent: number | null };
  current: { quantity: number | null; marketValue: number | null; weightPercent: number | null };
};
type HistoryPayload = { comparisonCount: number; changeCount: number; changes: ChangeRow[] };
type RankedStock = StockRecord & { totalValue: number; maxWeight: number; amcs: number; latest: string };
type FlowStock = { isin: string; name: string; added: number; exited: number; increased: number; decreased: number; netValue: number; netWeight: number; schemes: Set<string>; latest: string };

const inrCrore = (value: number) => '₹' + (value / 10000000).toLocaleString('en-IN', { maximumFractionDigits: 1 }) + ' Cr';
const count = (value: number) => value.toLocaleString('en-IN');
const pct = (value: number) => value.toFixed(2) + '%';

type View = 'widely-held' | 'biggest-bets' | 'conviction' | 'monthly-moves';

export default function SmartMoneyExplorer() {
  const [index, setIndex] = useState<IndexPayload | null>(null);
  const [history, setHistory] = useState<HistoryPayload | null>(null);
  const [query, setQuery] = useState('');
  const [view, setView] = useState<View>('widely-held');
  const [selectedIsin, setSelectedIsin] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true); setError('');
    try {
      const base = import.meta.env.BASE_URL + 'data/';
      const [indexResponse, historyResponse] = await Promise.all([
        fetch(base + 'stock-fund-index.json?t=' + Date.now()),
        fetch(base + 'historical-stock-changes.json?t=' + Date.now())
      ]);
      if (!indexResponse.ok) throw new Error('Reverse holdings index is not published.');
      const nextIndex = await indexResponse.json() as IndexPayload;
      if (!Array.isArray(nextIndex.stocks) || !nextIndex.stocks.length) throw new Error('The stock index is empty.');
      setIndex(nextIndex);
      if (historyResponse.ok) {
        const nextHistory = await historyResponse.json() as HistoryPayload;
        setHistory(Array.isArray(nextHistory.changes) ? nextHistory : null);
      } else setHistory(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to load Smart Money data.');
    } finally { setLoading(false); }
  };
  useEffect(() => { void load(); }, []);

  const ranked = useMemo<RankedStock[]>(() => (index?.stocks ?? []).map(stock => ({
    ...stock,
    totalValue: stock.funds.reduce((sum, fund) => sum + (fund.marketValue ?? 0), 0),
    maxWeight: Math.max(0, ...stock.funds.map(fund => fund.weightPercent ?? 0)),
    amcs: new Set(stock.funds.map(fund => fund.amc).filter(Boolean)).size,
    latest: stock.funds.map(fund => fund.asOf ?? '').filter(Boolean).sort().slice(-1)[0] ?? ''
  })), [index]);

  const flows = useMemo<FlowStock[]>(() => {
    const map = new Map<string, FlowStock>();
    for (const row of history?.changes ?? []) {
      let item = map.get(row.isin);
      if (!item) {
        item = { isin: row.isin, name: row.securityName, added: 0, exited: 0, increased: 0, decreased: 0, netValue: 0, netWeight: 0, schemes: new Set(), latest: row.toAsOf };
        map.set(row.isin, item);
      }
      item.schemes.add(row.schemeName);
      item.latest = row.toAsOf > item.latest ? row.toAsOf : item.latest;
      const oldValue = row.previous.marketValue ?? 0;
      const newValue = row.current.marketValue ?? 0;
      const oldWeight = row.previous.weightPercent ?? 0;
      const newWeight = row.current.weightPercent ?? 0;
      if (row.changeType === 'added') item.added++;
      else if (row.changeType === 'exited') item.exited++;
      else if (newValue > oldValue || newWeight > oldWeight) item.increased++;
      else if (newValue < oldValue || newWeight < oldWeight) item.decreased++;
      item.netValue += newValue - oldValue;
      item.netWeight += newWeight - oldWeight;
    }
    return [...map.values()];
  }, [history]);

  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    const matches = ranked.filter(stock => !term || stock.securityName.toLowerCase().includes(term) || stock.isin.toLowerCase().includes(term));
    if (view === 'biggest-bets') return matches.sort((a, b) => b.totalValue - a.totalValue);
    if (view === 'conviction') return matches.sort((a, b) => b.maxWeight - a.maxWeight);
    return matches.sort((a, b) => b.fundCount - a.fundCount);
  }, [ranked, query, view]);

  const filteredFlows = useMemo(() => {
    const term = query.trim().toLowerCase();
    return flows.filter(stock => !term || stock.name.toLowerCase().includes(term) || stock.isin.toLowerCase().includes(term))
      .sort((a, b) => (b.added + b.increased - b.exited - b.decreased) - (a.added + a.increased - a.exited - a.decreased));
  }, [flows, query]);

  const selected = ranked.find(stock => stock.isin === selectedIsin) ?? null;
  const totalValue = ranked.reduce((sum, stock) => sum + stock.totalValue, 0);
  const latest = index?.sources.map(source => source.asOf ?? '').filter(Boolean).sort().slice(-1)[0] ?? '—';
  const amcCount = new Set(index?.stocks.flatMap(stock => stock.funds.map(fund => fund.amc).filter(Boolean)) ?? []).size;

  return (
    <section className="panel smart-money-panel" id="smart-money">
      <div className="panel-head">
        <div>
          <div className="eyebrow"><Sparkles size={13} /> SMART MONEY · REVERSE HOLDINGS INTELLIGENCE</div>
          <h3>Follow where mutual funds are invested</h3>
          <p>See which stocks institutions own, where the largest disclosed positions sit, and how scheme holdings change month to month.</p>
        </div>
        <button type="button" className="filters" onClick={() => void load()}><RefreshCw size={15} /> Refresh</button>
      </div>

      {loading && <p>Loading verified stock and fund holdings…</p>}
      {error && !loading && <p className="empty">{error}</p>}
      {index && !loading && (
        <>
          <div className="smart-summary">
            <article><small>STOCKS INDEXED</small><strong>{count(index.stockCount)}</strong><span>ISIN-verified listed equities</span></article>
            <article><small>STOCK–SCHEME LINKS</small><strong>{count(index.fundHoldingCount)}</strong><span>Disclosed fund positions</span></article>
            <article><small>FUND HOUSES</small><strong>{count(amcCount)}</strong><span>Across current published data</span></article>
            <article><small>DISCLOSURE SNAPSHOT</small><strong className="smart-date">{latest}</strong><span>Latest date among indexed sources</span></article>
          </div>

          <div className="smart-toolbar">
            <div className="search-input"><Search size={15} /><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search a stock or ISIN…" /></div>
          </div>
          <div className="smart-tabs" role="tablist" aria-label="Smart Money rankings">
            <button className={view === 'widely-held' ? 'selected' : ''} onClick={() => setView('widely-held')}>Most widely held</button>
            <button className={view === 'biggest-bets' ? 'selected' : ''} onClick={() => setView('biggest-bets')}>Biggest collective bets</button>
            <button className={view === 'conviction' ? 'selected' : ''} onClick={() => setView('conviction')}>Highest fund weight</button>
            <button className={view === 'monthly-moves' ? 'selected' : ''} onClick={() => setView('monthly-moves')}>Monthly moves</button>
          </div>

          {view !== 'monthly-moves' ? (
            <div className="table-wrap">
              <table><thead><tr>
                <th>#</th><th>STOCK</th><th>FUNDS HOLDING</th><th>FUND HOUSES</th>
                {view === 'biggest-bets' ? <th>COLLECTIVE VALUE</th> : view === 'conviction' ? <th>TOP FUND WEIGHT</th> : <th>TOP FUND WEIGHT</th>}
                <th>AS OF</th>
              </tr></thead><tbody>
                {filtered.slice(0, 100).map((stock, i) => (
                  <tr key={stock.isin} className={selectedIsin === stock.isin ? 'smart-selected' : ''} onClick={() => setSelectedIsin(stock.isin)} style={{ cursor: 'pointer' }}>
                    <td>{i + 1}</td><td><b>{stock.securityName}</b><small>{stock.isin}</small></td>
                    <td>{count(stock.fundCount)}</td><td>{stock.amcs}</td>
                    <td>{view === 'biggest-bets' ? inrCrore(stock.totalValue) : pct(stock.maxWeight)}</td><td>{stock.latest || '—'}</td>
                  </tr>
                ))}
              </tbody></table>
              {filtered.length === 0 && <p className="empty">No matching stocks found.</p>}
            </div>
          ) : (
            <>
              {history && history.comparisonCount > 0 ? (
                <div className="table-wrap">
                  <table><thead><tr><th>#</th><th>STOCK</th><th>NEW ENTRIES</th><th>EXITS</th><th>INCREASED</th><th>REDUCED</th><th>NET REPORTED VALUE CHANGE</th><th>AS OF</th></tr></thead>
                    <tbody>{filteredFlows.slice(0, 100).map((stock, i) => (
                      <tr key={stock.isin}><td>{i + 1}</td><td><b>{stock.name}</b><small>{stock.isin} · {stock.schemes.size} schemes</small></td>
                        <td className="up">{stock.added}</td><td className="down">{stock.exited}</td><td className="up">{stock.increased}</td><td className="down">{stock.decreased}</td>
                        <td className={stock.netValue >= 0 ? 'up' : 'down'}>{stock.netValue >= 0 ? '+' : ''}{inrCrore(stock.netValue)}</td><td>{stock.latest}</td>
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
              ) : (
                <div className="smart-empty"><TrendingUp size={22} /><div>
                  <b>Monthly buying and selling rankings are being built</b>
                  <p>FundScope currently has validated holdings snapshots for the available reporting month, but not yet two consecutive monthly snapshots for the same schemes. Once the next monthly disclosures are ingested, this view will rank stocks by schemes adding, increasing, reducing and exiting positions. We do not estimate trades from a single snapshot.</p>
                </div></div>
              )}
            </>
          )}

          {view !== 'monthly-moves' && selected && (
            <div className="smart-detail">
              <div className="smart-detail-head"><div><div className="eyebrow">STOCK OWNERSHIP DETAIL</div><h4>{selected.securityName}</h4><small>{selected.isin} · {selected.fundCount} schemes · {selected.amcs} fund houses</small></div>
                <button type="button" className="filters" onClick={() => setSelectedIsin('')}>Close</button></div>
              <div className="table-wrap"><table><thead><tr><th>FUND / SCHEME</th><th>FUND HOUSE</th><th>QUANTITY</th><th>MARKET VALUE</th><th>WEIGHT IN FUND</th><th>AS OF</th><th>SOURCE</th></tr></thead>
                <tbody>{[...selected.funds].sort((a, b) => (b.weightPercent ?? 0) - (a.weightPercent ?? 0)).map((fund, i) => (
                  <tr key={(fund.amc ?? '') + (fund.schemeCode ?? '') + i}><td><b>{fund.schemeName}</b></td><td>{fund.amc ?? '—'}</td>
                    <td>{fund.quantity == null ? '—' : count(fund.quantity)}</td><td>{fund.marketValue == null ? '—' : inrCrore(fund.marketValue)}</td>
                    <td>{fund.weightPercent == null ? '—' : pct(fund.weightPercent)}</td><td>{fund.asOf ?? '—'}</td>
                    <td>{fund.sourceUrl ? <a href={fund.sourceUrl} target="_blank" rel="noreferrer">Disclosure ↗</a> : '—'}</td>
                  </tr>
                ))}</tbody></table></div>
            </div>
          )}

          <footer>Published data only · Stock ownership is matched by validated Indian equity ISIN · Aggregate value is the sum of reported scheme market values, not net investor inflows · Sources: {index.sources.map(source => source.amc ?? source.file).join(', ')} · Index generated {new Date(index.generatedAt).toLocaleString('en-IN')}</footer>
        </>
      )}
    </section>
  );
}
