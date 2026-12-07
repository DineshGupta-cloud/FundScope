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

type ManifestPortfolio = {
  amc: string;
  file: string;
  historyFile: string;
  asOf: string;
  recordCount: number;
  schemeCount: number;
  schemes: { code: string; name: string }[];
  sourcePage?: string;
  sourceFile?: string;
};

type PortfolioManifest = {
  schemaVersion: number;
  amcCount: number;
  recordCount: number;
  schemeCount: number;
  portfolios: ManifestPortfolio[];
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
  const [manifest, setManifest] = useState<PortfolioManifest | null>(null);
  const [selectedKey, setSelectedKey] = useState('');
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const base = import.meta.env.BASE_URL + 'data/';
      const manifestResponse = await fetch(base + 'portfolio-manifest.json?t=' + Date.now());
      if (!manifestResponse.ok) {
        throw new Error('Portfolio manifest is not published yet. Run the AMC ingestion workflow.');
      }
      const nextManifest = await manifestResponse.json() as PortfolioManifest;
      if (!Array.isArray(nextManifest.portfolios) || nextManifest.portfolios.length === 0) {
        throw new Error('The portfolio manifest contains no AMC datasets.');
      }

      const loaded = await Promise.all(nextManifest.portfolios.map(async (entry) => {
        const response = await fetch(base + encodeURIComponent(entry.file) + '?t=' + Date.now());
        if (!response.ok) {
          throw new Error('Unable to load ' + entry.amc + ' portfolio file: ' + entry.file);
        }
        const payload = await response.json() as PortfolioPayload;
        if (!Array.isArray(payload.holdings) || payload.holdings.length === 0) {
          throw new Error(entry.amc + ' portfolio file has no holdings.');
        }
        if (payload.amc !== entry.amc || payload.asOf !== entry.asOf ||
            payload.holdings.length !== entry.recordCount) {
          throw new Error(entry.amc + ' portfolio file does not match the published manifest.');
        }
        return payload;
      }));

      setManifest(nextManifest);
      setData(loaded);
      setSelectedKey((current) => {
        const available = loaded.flatMap((portfolio) => portfolio.holdings);
        if (current && available.some((holding) => holding.amc + '::' + holding.schemeCode === current)) {
          return current;
        }
        const first = available[0];
        return first ? first.amc + '::' + first.schemeCode : '';
      });
    } catch (reason) {
      setData(null);
      setManifest(null);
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

  const totalRecords = manifest?.recordCount ?? 0;
  const totalSchemes = manifest?.schemeCount ?? schemes.length;

  return (
    <section className="panel" style={{ marginTop: 24 }}>
      <div className="panel-head">
        <div>
          <div className="eyebrow">FUND EXPLORER · OFFICIAL AMC DISCLOSURES</div>
          <h3>Explore mutual fund portfolios</h3>
          <p>Choose any scheme discovered in the published AMC portfolio datasets.</p>
        </div>
        <button type="button" className="filters" onClick={() => void load()} aria-label="Refresh fund portfolio data"><RefreshCw size={16} /> Refresh</button>
      </div>

      {loading && <p>Loading fund portfolios…</p>}
      {error && !loading && <p className="empty">{error}</p>}

      {data && manifest && !loading && (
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
            {totalRecords.toLocaleString('en-IN')} records across {totalSchemes} schemes from {manifest.amcCount} AMCs
            <span><a href={selectedScheme?.sourceUrl || 'https://www.amfiindia.com/online-center/portfolio-disclosure'} target="_blank" rel="noreferrer">Official disclosure <ExternalLink size={12} /></a></span>
          </footer>
        </>
      )}
    </section>
  );
}
