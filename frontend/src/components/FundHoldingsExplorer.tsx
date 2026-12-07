import { useEffect, useMemo, useState } from 'react';
import { Search, RefreshCw, ExternalLink } from 'lucide-react';

type Holding = {
  amc: string;
  schemeCode: string;
  schemeName: string;
  securityName: string;
  isin: string;
  quantity: number | null;
  marketValue: number | null;
  weightPercent: number | null;
  asOf: string;
  sourceUrl: string;
};

type PortfolioPayload = {
  amc: string;
  asOf: string;
  recordCount: number;
  schemeCount: number;
  holdings: Holding[];
};

const number = (value: number | null) =>
  value == null ? '—' : value.toLocaleString('en-IN', { maximumFractionDigits: 2 });

export default function FundHoldingsExplorer() {
  const [data, setData] = useState<PortfolioPayload | null>(null);
  const [selectedCode, setSelectedCode] = useState('');
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = () => {
    setLoading(true);
    setError('');
    fetch(`${import.meta.env.BASE_URL}data/ppfas-holdings.json?t=${Date.now()}`)
      .then((response) => {
        if (!response.ok) throw new Error('Fund portfolio data is not published.');
        return response.json() as Promise<PortfolioPayload>;
      })
      .then((payload) => {
        if (!Array.isArray(payload.holdings) || payload.holdings.length === 0) {
          throw new Error('The published fund portfolio contains no holdings.');
        }
        setData(payload);
        setSelectedCode((current) => current || payload.holdings[0].schemeCode);
      })
      .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : 'Unable to load fund portfolio data.'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  const schemes = useMemo(() => {
    if (!data) return [];
    const grouped = new Map<string, { code: string; name: string; count: number }>();
    data.holdings.forEach((holding) => {
      const current = grouped.get(holding.schemeCode);
      if (current) current.count += 1;
      else grouped.set(holding.schemeCode, { code: holding.schemeCode, name: holding.schemeName, count: 1 });
    });
    return [...grouped.values()].sort((a, b) => a.name.localeCompare(b.name));
  }, [data]);

  const selectedScheme = schemes.find((scheme) => scheme.code === selectedCode) ?? schemes[0];
  const holdings = useMemo(() => {
    if (!data || !selectedScheme) return [];
    const term = query.trim().toLowerCase();
    return data.holdings
      .filter((holding) => holding.schemeCode === selectedScheme.code)
      .filter((holding) => !term || holding.securityName.toLowerCase().includes(term) || holding.isin.toLowerCase().includes(term))
      .sort((a, b) => (b.weightPercent ?? -1) - (a.weightPercent ?? -1));
  }, [data, selectedScheme, query]);

  return (
    <section className="panel" style={{ marginTop: 24 }}>
      <div className="panel-head">
        <div>
          <div className="eyebrow">FUND EXPLORER · OFFICIAL AMC DISCLOSURE</div>
          <h3>Explore mutual fund portfolios</h3>
          <p>Choose a PPFAS scheme to inspect its disclosed stock positions.</p>
        </div>
        <button type="button" className="filters" onClick={load} aria-label="Refresh fund portfolio data"><RefreshCw size={16} /> Refresh</button>
      </div>

      {loading && <p>Loading fund portfolios…</p>}
      {error && !loading && <p className="empty">{error}</p>}

      {data && !loading && (
        <>
          <div className="filters" style={{ display: 'flex', flexWrap: 'wrap', gap: 8, margin: '14px 0' }}>
            {schemes.map((scheme) => (
              <button type="button" key={scheme.code} className={selectedScheme?.code === scheme.code ? 'chosen' : ''}
                onClick={() => { setSelectedCode(scheme.code); setQuery(''); }}>
                {scheme.name} ({scheme.count})
              </button>
            ))}
          </div>

          <div style={{ display: 'flex', gap: 10, alignItems: 'center', margin: '14px 0' }}>
            <Search size={18} />
            <input aria-label="Search holdings within selected fund" value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Filter holdings by company name or ISIN…"
              style={{ width: '100%', boxSizing: 'border-box' }} />
          </div>

          <div className="section-title" style={{ marginTop: 12 }}>
            <div>
              <h3>{selectedScheme?.name}</h3>
              <p>{selectedScheme?.code} · {holdings.length} matching positions · As of {data.asOf}</p>
            </div>
            <span className="tag">{data.amc}</span>
          </div>

          <div className="table-wrap">
            <table>
              <thead><tr><th>SECURITY</th><th>ISIN</th><th>QUANTITY</th><th>MARKET VALUE</th><th>WEIGHT</th></tr></thead>
              <tbody>
                {holdings.map((holding) => (
                  <tr key={`${holding.schemeCode}-${holding.isin}`}>
                    <td><b>{holding.securityName}</b></td>
                    <td>{holding.isin}</td>
                    <td>{number(holding.quantity)}</td>
                    <td>{number(holding.marketValue)}</td>
                    <td>{holding.weightPercent == null ? '—' : `${holding.weightPercent.toFixed(2)}%`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {holdings.length === 0 && <p className="empty">No matching securities in this scheme.</p>}
          </div>
          <footer>
            {data.recordCount.toLocaleString('en-IN')} records across {data.schemeCount} schemes
            <span><a href={holdings[0]?.sourceUrl ?? 'https://amc.ppfas.com/downloads/portfolio-disclosure/'} target="_blank" rel="noreferrer">Official disclosure <ExternalLink size={12} /></a></span>
          </footer>
        </>
      )}
    </section>
  );
}
