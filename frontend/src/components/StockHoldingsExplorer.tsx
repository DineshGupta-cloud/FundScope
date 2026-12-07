import { useEffect, useMemo, useState } from 'react';
import { Search, RefreshCw } from 'lucide-react';

type FundPosition = {
  amc?: string;
  schemeCode?: string;
  schemeName: string;
  quantity: number | null;
  marketValue: number | null;
  weightPercent: number | null;
  asOf?: string | null;
  sourceUrl?: string | null;
};

type StockRecord = {
  isin: string;
  securityName: string;
  fundCount: number;
  funds: FundPosition[];
};

type IndexPayload = {
  schemaVersion: number;
  generatedAt: string;
  stockCount: number;
  fundHoldingCount: number;
  sources: { file: string; amc?: string; asOf?: string | null; recordCount: number }[];
  stocks: StockRecord[];
};

const money = (value: number | null) =>
  value == null ? '—' : value.toLocaleString('en-IN', { maximumFractionDigits: 2 });

export default function StockHoldingsExplorer() {
  const [payload, setPayload] = useState<IndexPayload | null>(null);
  const [query, setQuery] = useState('');
  const [selectedIsin, setSelectedIsin] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = () => {
    setLoading(true);
    setError('');
    fetch(`${import.meta.env.BASE_URL}data/stock-fund-index.json?t=${Date.now()}`)
      .then((response) => {
        if (!response.ok) throw new Error('Reverse holdings index is not published yet.');
        return response.json() as Promise<IndexPayload>;
      })
      .then((data) => {
        if (!Array.isArray(data.stocks) || data.stocks.length === 0) {
          throw new Error('The published reverse holdings index is empty.');
        }
        setPayload(data);
        setSelectedIsin((current) => current || data.stocks[0].isin);
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Unable to load holdings data.'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  const matches = useMemo(() => {
    const term = query.trim().toLowerCase();
    if (!payload) return [];
    return payload.stocks
      .filter((stock) => !term || stock.securityName.toLowerCase().includes(term) || stock.isin.toLowerCase().includes(term))
      .slice(0, 20);
  }, [payload, query]);

  const selected = payload?.stocks.find((stock) => stock.isin === selectedIsin) ?? matches[0] ?? null;

  return (
    <section className="panel" style={{ marginTop: 24 }}>
      <div className="panel-head">
        <div>
          <div className="eyebrow">LIVE DATASET · AMC DISCLOSURES</div>
          <h3>Which mutual funds hold this stock?</h3>
          <p>Search by company name or ISIN to see disclosed scheme-level positions.</p>
        </div>
        <button type="button" className="filters" onClick={load} aria-label="Refresh holdings data"><RefreshCw size={16} /> Refresh</button>
      </div>

      <div style={{ display: 'flex', gap: 10, alignItems: 'center', margin: '14px 0' }}>
        <Search size={18} />
        <input
          aria-label="Search stocks by name or ISIN"
          value={query}
          onChange={(event) => { setQuery(event.target.value); setSelectedIsin(''); }}
          placeholder="Search stock name or ISIN, e.g. Bajaj Holdings..."
          style={{ width: '100%', boxSizing: 'border-box' }}
        />
      </div>

      {loading && <p>Loading reverse holdings index…</p>}
      {error && !loading && <p className="empty">{error} Run the updated “Refresh PPFAS portfolio holdings” workflow after the parser fix.</p>}

      {payload && !loading && (
        <>
          <div className="tag" style={{ display: 'inline-block', marginBottom: 12 }}>
            {payload.stockCount.toLocaleString('en-IN')} stocks · {payload.fundHoldingCount.toLocaleString('en-IN')} stock-fund positions
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'minmax(210px, 0.8fr) minmax(0, 2fr)', gap: 16 }}>
            <div className="table-wrap" style={{ maxHeight: 360, overflowY: 'auto' }}>
              {matches.map((stock) => (
                <button
                  type="button"
                  key={stock.isin}
                  onClick={() => setSelectedIsin(stock.isin)}
                  style={{
                    width: '100%', display: 'block', textAlign: 'left', padding: 12,
                    border: 0, borderBottom: '1px solid var(--line, #263548)',
                    background: selected?.isin === stock.isin ? 'rgba(66,201,163,.12)' : 'transparent',
                    color: 'inherit', cursor: 'pointer'
                  }}
                >
                  <b>{stock.securityName}</b>
                  <small style={{ display: 'block', opacity: .7 }}>{stock.isin} · {stock.fundCount} funds</small>
                </button>
              ))}
              {matches.length === 0 && <p className="empty">No matching stock found.</p>}
            </div>

            <div className="table-wrap">
              {selected ? (
                <>
                  <div style={{ padding: 12 }}>
                    <h4 style={{ margin: 0 }}>{selected.securityName}</h4>
                    <small>{selected.isin} · held by {selected.fundCount} schemes</small>
                  </div>
                  <table>
                    <thead><tr><th>FUND / SCHEME</th><th>AMC</th><th>QUANTITY</th><th>VALUE</th><th>WEIGHT</th><th>AS OF</th></tr></thead>
                    <tbody>
                      {selected.funds.map((fund) => (
                        <tr key={`${fund.amc}-${fund.schemeCode}-${fund.schemeName}`}>
                          <td><b>{fund.schemeName}</b></td>
                          <td>{fund.amc ?? '—'}</td>
                          <td>{money(fund.quantity)}</td>
                          <td>{money(fund.marketValue)}</td>
                          <td>{fund.weightPercent == null ? '—' : `${fund.weightPercent.toFixed(2)}%`}</td>
                          <td>{fund.asOf ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </>
              ) : <p className="empty">Select a stock to view its funds.</p>}
            </div>
          </div>
          <footer>
            Source files: {payload.sources.map((source) => source.amc ?? source.file).join(', ')}
            <span>Index generated {new Date(payload.generatedAt).toLocaleString('en-IN')}</span>
          </footer>
        </>
      )}
    </section>
  );
}
