import { useEffect, useMemo, useState } from 'react';
import { Activity, Database, Layers3, Search, ShieldCheck, TrendingUp, Wallet } from 'lucide-react';
import StockHoldingsExplorer from './components/StockHoldingsExplorer';
import FundHoldingsExplorer from './components/FundHoldingsExplorer';
import FundOverlapExplorer from './components/FundOverlapExplorer';
import StockCoOwnershipExplorer from './components/StockCoOwnershipExplorer';
import HistoricalHoldingsExplorer from './components/HistoricalHoldingsExplorer';
import NavExplorer from './components/NavExplorer';
import SmartMoneyExplorer from './components/SmartMoneyExplorer';

type Portfolio = {
  amc: string;
  file: string;
  asOf: string;
  recordCount: number;
  schemeCount: number;
  schemes: { code: string; name: string }[];
  sourcePage?: string;
};
type Manifest = {
  generatedAt: string;
  amcCount: number;
  recordCount: number;
  schemeCount: number;
  disclosedSchemeCount?: number;
  portfolios: Portfolio[];
};
type RegistryAmc = {
  name: string;
  amfiFundId: string;
  monthlyPortfolioDisclosureUrl: string;
  adapter: { status: 'active' | 'blocked' | 'discovered'; note?: string | null; reason?: string | null };
};
type Registry = {
  generatedAt: string;
  amcCount: number;
  adapterStatusCounts: { active: number; blocked: number; discovered: number };
  amcs: RegistryAmc[];
};
type ReverseIndex = { generatedAt: string; stockCount: number; fundHoldingCount: number };
type DashboardData = { manifest: Manifest; registry: Registry; reverse: ReverseIndex };

const fmt = (value: number) => value.toLocaleString('en-IN');
const dateLabel = (value?: string) => value
  ? new Date(value + 'T00:00:00').toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })
  : 'Not available';

export default function App() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [amcQuery, setAmcQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');

  useEffect(() => {
    const base = import.meta.env.BASE_URL + 'data/';
    Promise.all([
      fetch(base + 'portfolio-manifest.json').then(r => { if (!r.ok) throw new Error('Portfolio manifest unavailable'); return r.json() as Promise<Manifest>; }),
      fetch(base + 'amc-registry.json').then(r => { if (!r.ok) throw new Error('AMFI AMC registry unavailable'); return r.json() as Promise<Registry>; }),
      fetch(base + 'stock-fund-index.json').then(r => { if (!r.ok) throw new Error('Reverse holdings index unavailable'); return r.json() as Promise<ReverseIndex>; })
    ]).then(([manifest, registry, reverse]) => {
      if (!Array.isArray(manifest.portfolios) || !Array.isArray(registry.amcs)) throw new Error('Published data has an invalid structure');
      setData({ manifest, registry, reverse });
    }).catch((reason: unknown) => setError(reason instanceof Error ? reason.message : 'Unable to load FundScope datasets'))
      .finally(() => setLoading(false));
  }, []);

  const portfolioByAmc = useMemo(() => {
    const map = new Map<string, Portfolio>();
    data?.manifest.portfolios.forEach(p => map.set(p.amc.trim().toLowerCase(), p));
    return map;
  }, [data]);

  const coverage = useMemo(() => {
    if (!data) return [];
    return data.registry.amcs.map(amc => {
      const portfolio = portfolioByAmc.get(amc.name.trim().toLowerCase());
      const age = portfolio ? Math.floor((Date.now() - new Date(portfolio.asOf + 'T00:00:00Z').getTime()) / 86400000) : null;
      const status = amc.adapter.status === 'blocked' ? 'blocked'
        : portfolio ? (age !== null && age > 45 ? 'stale' : 'published')
        : 'not published';
      return { ...amc, portfolio, age, status };
    });
  }, [data, portfolioByAmc]);

  const filteredAmcs = useMemo(() => {
    const term = amcQuery.trim().toLowerCase();
    return coverage.filter(row =>
      (!term || row.name.toLowerCase().includes(term) || row.amfiFundId.includes(term)) &&
      (statusFilter === 'all' || row.status === statusFilter)
    );
  }, [coverage, amcQuery, statusFilter]);

  const latestDate = data?.manifest.portfolios
    .map(p => p.asOf).sort()[data.manifest.portfolios.length - 1];

  return (
    <div className="shell">
      <aside className="sidebar">
        <a className="brand" href="#overview"><Activity /> <b>fundscope<span> india</span></b></a>
        <small className="muted">PORTFOLIO INTELLIGENCE</small>
        <nav>
          <a className="active" href="#overview">▦　Overview</a>
          <a href="#stock-lookup">⌕　Stock lookup</a>
          <a href="#fund-explorer">◫　Fund explorer</a>
          <a href="#fund-overlap">◎　Fund overlap</a>
          <a href="#stock-coownership">⇄　Stock compare</a>
          <a href="#smart-money">✦　Smart Money</a>
          <a href="#historical">↗　Historical changes</a>
          <a href="#amc-coverage">◉　AMC coverage</a>
          <a href="#nav-explorer">▤　NAV explorer</a>
        </nav>
        <div className="side-note"><ShieldCheck size={15} /> Official-source data<br /><small>AMFI directory · AMC disclosures</small></div>
      </aside>

      <main id="overview">
        <header>
          <span>Workspace / <b>Overview</b></span>
          <span className="tag">● PUBLIC DATA · MONTHLY DISCLOSURES</span>
        </header>

        <section className="intro">
          <div>
            <div className="eyebrow"><Activity size={14} /> INDIAN MUTUAL FUND PORTFOLIO INTELLIGENCE</div>
            <h1>Know what every fund <em>owns.</em></h1>
            <p>Search stocks, inspect scheme portfolios, compare fund exposure and follow monthly changes.</p>
          </div>
          <span className="snapshot">Latest published portfolio: {dateLabel(latestDate)}</span>
        </section>

        {loading && <section className="panel status-panel">Loading verified FundScope datasets…</section>}
        {error && !loading && <section className="panel status-panel error">{error}. The published data files must be refreshed in GitHub Actions.</section>}

        {data && !loading && (
          <>
            <div className="metrics">
              <article className="metric"><Wallet /><small>AMC PORTFOLIOS PUBLISHED</small><strong>{fmt(data.manifest.amcCount)}</strong><p>of {fmt(data.registry.amcCount)} AMFIs-listed AMCs</p></article>
              <article className="metric"><Layers3 /><small>SCHEMES WITH ISIN HOLDINGS</small><strong>{fmt(data.manifest.schemeCount)}</strong><p>{fmt(data.manifest.disclosedSchemeCount ?? data.manifest.schemeCount)} total scheme disclosures</p></article>
              <article className="metric"><Database /><small>HOLDING RECORDS</small><strong>{fmt(data.manifest.recordCount)}</strong><p>Validated published positions</p></article>
              <article className="metric"><TrendingUp /><small>LISTED EQUITIES INDEXED</small><strong>{fmt(data.reverse.stockCount)}</strong><p>{fmt(data.reverse.fundHoldingCount)} stock–scheme links</p></article>
            </div>

            <section className="coverage-summary">
              <div>
                <div className="eyebrow">DATA COVERAGE</div>
                <h2>{data.manifest.amcCount} of {data.registry.amcCount} AMC portfolios published</h2>
                <p>AMFI provides the central AMC directory. Holdings are taken from official monthly disclosures and shown only after validation.</p>
              </div>
              <div className="coverage-numbers">
                <span><b>{data.registry.adapterStatusCounts.active}</b> configured adapters</span>
                <span><b>{data.registry.adapterStatusCounts.discovered}</b> discovered, not onboarded</span>
                <span><b>{data.registry.adapterStatusCounts.blocked}</b> blocked sources</span>
              </div>
            </section>

            <section className="panel" id="amc-coverage">
              <div className="panel-head">
                <div><div className="eyebrow">AMFI CENTRAL DIRECTORY</div><h3>AMC disclosure coverage</h3><p>Configured adapters are not the same as validated, published holdings.</p></div>
                <span className="tag">{data.registry.amcCount} AMCs</span>
              </div>
              <div className="coverage-controls">
                <div className="search-input"><Search size={16} /><input value={amcQuery} onChange={e => setAmcQuery(e.target.value)} placeholder="Search AMC name or AMFI ID…" /></div>
                <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)} aria-label="Filter AMC coverage">
                  <option value="all">All statuses</option><option value="published">Published</option><option value="not published">Not published</option><option value="stale">Stale</option><option value="blocked">Blocked</option>
                </select>
              </div>
              <div className="table-wrap">
                <table><thead><tr><th>ASSET MANAGEMENT COMPANY</th><th>AMFI ID</th><th>HOLDINGS STATUS</th><th>SCHEMES</th><th>REPORTING DATE</th><th>OFFICIAL SOURCE</th></tr></thead>
                  <tbody>{filteredAmcs.map(amc => <tr key={amc.amfiFundId}>
                    <td><b>{amc.name}</b><small>{amc.adapter.note || amc.adapter.reason || 'Listed in AMFI central directory'}</small></td>
                    <td>{amc.amfiFundId}</td>
                    <td><span className={'coverage-status ' + amc.status.replace(/\\s+/g, '-')}>{amc.status}</span></td>
                    <td>{amc.portfolio ? fmt(amc.portfolio.schemeCount) : '—'}</td>
                    <td>{amc.portfolio ? dateLabel(amc.portfolio.asOf) : '—'}</td>
                    <td><a href={amc.monthlyPortfolioDisclosureUrl} target="_blank" rel="noreferrer">Disclosure ↗</a></td>
                  </tr>)}</tbody>
                </table>
                {filteredAmcs.length === 0 && <p className="empty">No AMCs match this filter.</p>}
              </div>
              <footer>Showing {filteredAmcs.length} of {coverage.length} AMCs · Status is based on the published portfolio manifest and registry access configuration.</footer>
            </section>

            <div id="stock-lookup"><StockHoldingsExplorer /></div>
            <div id="fund-explorer"><FundHoldingsExplorer /></div>
            <FundOverlapExplorer />
            <StockCoOwnershipExplorer />
            <SmartMoneyExplorer />
            <div id="historical"><HistoricalHoldingsExplorer /></div>
            <div id="nav-explorer"><NavExplorer /></div>
          </>
        )}

        <p className="disclaimer">FundScope India uses AMFI for AMC discovery and official AMC portfolio disclosures for scheme holdings. Coverage is partial and shown explicitly. NAV is not stock-level holdings. Research and education only; not investment advice.</p>
      </main>
    </div>
  );
}
