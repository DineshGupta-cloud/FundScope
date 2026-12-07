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
  sourcePage?: string;
  sourceFile?: string;
  recordCount: number;
  schemeCount: number;
  holdings: Holding[];
};

type SchemeOption = {
  key: string;
  amc: string;
  code: string;
  name: string;
  count: number;
  asOf: string;
  sourceUrl: string;
};

const number = (value: number | null) =>
  value == null ? '—' : value.toLocaleString('en-IN', { maximumFractionDigits: 2 });

export default function FundHoldingsExplorer() {
  const [data, setData] = useState<PortfolioPayload[] | null>(null);
  const [selectedKey, setSelectedKey] = useState('');
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const files = ['ppfas-holdings.json', 'abakkus-holdings.json'];
      const results = await Promise.all(files.map(async (file) => {
        const response = await fetch(import.meta.env.BASE_URL + 'data/' + file + '?t=' + Date.now());
        if (!response.ok) return null;
        const payload = await response.json() as PortfolioPayload;
        return Array.isArray(payload.holdings) && payload.holdings.length > 0 ? payload : null;
      }));
      const available = results.filter((payload): payload is PortfolioPayload => payload !== null);
      if (available.length === 0) {
        throw new Error('No official fund portfolio data is currently published.');
      }
      setData(available);
      setSelectedKey((current) => current || (available[0].amc + '::' + available[0].holdings[0].schemeCode));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to load fund portfolio data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { void load(); }, []);

  const schemes = useMemo(() => {
    if (!data) return [];
    const grouped = new Map<string, SchemeOption>();
    data.forEach((portfolio) => {
      portfolio.holdings.forEach((holding) => {
        const key = holding.amc + '::' + holding.schemeCode;
        const current = grouped.get(key);
        if (current) {
          current.count += 1;
        } else {
          grouped.set(key, {
            key,
            amc: holding.amc,
            code: holding.schemeCode,
            name: holding.schemeName,
            count: 1,
            asOf: holding.asOf || portfolio.asOf,
            sourceUrl: holding.sourceUrl || portfolio.sourceFile || portfolio.sourcePage || '',
          });
        }
      });
    });
    return [...grouped.values()].sort((a, b) =>
      a.amc.localeCompare(b.amc) || a.name.localeCompare(b.name));
  }, [data]);

  const selectedScheme = schemes.find((scheme) => scheme.key === selectedKey) ?? schemes[0];
  const holdings = useMemo(() => {
    if (!data || !selectedScheme) return [];
    const term = query.trim().toLowerCase();
    return data.flatMap((portfolio) => portfolio.holdings)
      .filter((holding) => holding.amc === selectedScheme.amc && holding.schemeCode === selectedScheme.code)
      .filter((holding) => !term || holding.securityName.toLowerCase().includes(term) || holding.isin.toLowerCase().includes(term))
      .sort((a, b) => (b.weightPercent ?? -1) - (a.weightPercent ?? -1));
  }, [data, selectedScheme, query]);

  const totalRecords = data?.reduce((total, portfolio) => total + portfolio.recordCount, 0) ?? 0;
  const totalSchemes = schemes.length;

  return (
    <section className="panel" style={{ marginTop: 24 }}>
      <div className="panel-head">
        <div>
          <div className="eyebrow">FUND EXPLORER · OFFICIAL AMC DISCLOSURES</div>
          <h3>Explore mutual fund portfolios</h3>
          <p>Choose a scheme from the available AMC disclosures to inspect its stock positions.</p>
        </div>
        <button type="button" className="filters" onClick={() => void load()} aria-label="Refresh fund portfolio data"><RefreshCw size={16} /> Refresh</button>
      </div>

      {loading && <p>Loading fund portfolios…</p>}
      {error && !loading && <p className="empty">{error}</p>}

      {data && !loading && (
        <>
          <div className="filters" style={{ display: 'flex', flexWrap: 'wrap', gap: 8, margin: '14px 0' }}>
            {schemes.map((scheme) => (
              <button type="button" key={scheme.key} className={selectedScheme?.key === scheme.key ? 'chosen' : ''}
                onClick={() => { setSelectedKey(scheme.key); setQuery(''); }}>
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
              <p>{selectedScheme?.code} · {holdings.length} matching positions · As of {selectedScheme?.asOf}</p>
            </div>
            <span className="tag">{selectedScheme?.amc}</span>
          </div>

          <div className="table-wrap">
            <table>
              <thead><tr><th>SECURITY</th><th>ISIN</th><th>QUANTITY</th><th>MARKET VALUE (₹)</th><th>WEIGHT</th></tr></thead>
              <tbody>
                {holdings.map((holding) => (
                  <tr key={holding.amc + '-' + holding.schemeCode + '-' + holding.isin}>
                    <td><b>{holding.securityName}</b></td>
                    <td>{holding.isin}</td>
                    <td>{number(holding.quantity)}</td>
                    <td>{number(holding.marketValue)}</td>
                    <td>{holding.weightPercent == null ? '—' : holding.weightPercent.toFixed(2) + '%'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {holdings.length === 0 && <p className="empty">No matching securities in this scheme.</p>}
          </div>
          <footer>
            {totalRecords.toLocaleString('en-IN')} records across {totalSchemes} schemes from {data.length} AMCs
            <span><a href={selectedScheme?.sourceUrl || 'https://www.amfiindia.com/online-center/portfolio-disclosure'} target="_blank" rel="noreferrer">Official disclosure <ExternalLink size={12} /></a></span>
          </footer>
        </>
      )}
    </section>
  );
}
