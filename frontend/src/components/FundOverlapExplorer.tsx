import { useEffect, useMemo, useState } from 'react';
import { Layers3, Plus, Search, X } from 'lucide-react';

type FundPosition = {
  amc: string;
  schemeCode: string;
  schemeName: string;
  quantity: number | null;
  marketValue: number | null;
  weightPercent: number | null;
  asOf: string;
};
type StockRecord = {
  isin: string;
  securityName: string;
  funds: FundPosition[];
};
type ReverseIndex = {
  generatedAt: string;
  stocks: StockRecord[];
};
type Position = {
  isin: string;
  securityName: string;
  weightPercent: number;
  marketValue: number | null;
  asOf: string;
};
type FundOption = {
  key: string;
  amc: string;
  schemeCode: string;
  schemeName: string;
  asOf: string;
  stockCount: number;
  positions: Map<string, Position>;
};
type OverlapRow = {
  isin: string;
  securityName: string;
  weights: number[];
  contribution: number;
};

const pct = (value: number) => value.toFixed(2) + '%';
const money = (value: number | null) => value == null
  ? '—'
  : '₹' + value.toLocaleString('en-IN', { maximumFractionDigits: 0 });

function buildFunds(stocks: StockRecord[]): FundOption[] {
  const grouped = new Map<string, FundOption>();
  for (const stock of stocks) {
    for (const holding of stock.funds) {
      if (holding.weightPercent == null || !Number.isFinite(holding.weightPercent)) continue;
      const key = holding.amc + '::' + holding.schemeCode;
      let fund = grouped.get(key);
      if (!fund) {
        fund = {
          key,
          amc: holding.amc,
          schemeCode: holding.schemeCode,
          schemeName: holding.schemeName,
          asOf: holding.asOf,
          stockCount: 0,
          positions: new Map<string, Position>(),
        };
        grouped.set(key, fund);
      }
      fund.positions.set(stock.isin, {
        isin: stock.isin,
        securityName: stock.securityName,
        weightPercent: holding.weightPercent,
        marketValue: holding.marketValue,
        asOf: holding.asOf,
      });
    }
  }
  return [...grouped.values()]
    .map(fund => ({ ...fund, stockCount: fund.positions.size }))
    .sort((a, b) => a.schemeName.localeCompare(b.schemeName) || a.amc.localeCompare(b.amc));
}

export default function FundOverlapExplorer() {
  const [funds, setFunds] = useState<FundOption[]>([]);
  const [fundA, setFundA] = useState('');
  const [fundB, setFundB] = useState('');
  const [fundC, setFundC] = useState('');
  const [includeThird, setIncludeThird] = useState(false);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    fetch(import.meta.env.BASE_URL + 'data/stock-fund-index.json')
      .then(response => {
        if (!response.ok) throw new Error('Reverse holdings index is not available.');
        return response.json() as Promise<ReverseIndex>;
      })
      .then(payload => {
        if (!Array.isArray(payload.stocks)) throw new Error('Reverse holdings index has an invalid format.');
        const nextFunds = buildFunds(payload.stocks);
        if (nextFunds.length < 2) throw new Error('At least two published funds are required for overlap analysis.');
        setFunds(nextFunds);
        setFundA(nextFunds[0].key);
        setFundB(nextFunds[1].key);
        setFundC(nextFunds[2]?.key ?? '');
      })
      .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : 'Unable to load overlap data.'))
      .finally(() => setLoading(false));
  }, []);

  const selectedFunds = useMemo(() => {
    const keys = includeThird ? [fundA, fundB, fundC] : [fundA, fundB];
    return keys.map(key => funds.find(fund => fund.key === key)).filter((fund): fund is FundOption => Boolean(fund));
  }, [funds, fundA, fundB, fundC, includeThird]);

  const overlapRows = useMemo(() => {
    if (selectedFunds.length < 2) return [];
    const [first, ...rest] = selectedFunds;
    const rows: OverlapRow[] = [];
    first.positions.forEach(position => {
      const matches = rest.map(fund => fund.positions.get(position.isin));
      if (matches.some(match => !match)) return;
      const weights = [position.weightPercent, ...matches.map(match => match!.weightPercent)];
      rows.push({
        isin: position.isin,
        securityName: position.securityName,
        weights,
        contribution: Math.min(...weights),
      });
    });
    return rows.sort((a, b) => b.contribution - a.contribution || a.securityName.localeCompare(b.securityName));
  }, [selectedFunds]);

  const visibleRows = useMemo(() => {
    const term = query.trim().toLowerCase();
    return overlapRows.filter(row => !term || row.securityName.toLowerCase().includes(term) || row.isin.toLowerCase().includes(term));
  }, [overlapRows, query]);

  const overlapPercent = overlapRows.reduce((sum, row) => sum + row.contribution, 0);
  const optionsForB = funds.filter(fund => fund.key !== fundA);
  const optionsForC = funds.filter(fund => fund.key !== fundA && fund.key !== fundB);

  return (
    <section className="panel overlap-panel" id="fund-overlap">
      <div className="panel-head">
        <div>
          <div className="eyebrow"><Layers3 size={14} /> PORTFOLIO SIMILARITY</div>
          <h3>Fund overlap analyser</h3>
          <p>Compare the stocks shared by two or three schemes, using their published portfolio weights.</p>
        </div>
        <span className="tag">ISIN matched</span>
      </div>

      {loading && <p>Loading published fund holdings…</p>}
      {error && !loading && <p className="empty">{error}</p>}

      {!loading && !error && (
        <>
          <div className="overlap-selectors">
            <label>FUND A
              <select value={fundA} onChange={event => {
                const value = event.target.value;
                setFundA(value);
                if (value === fundB) setFundB(funds.find(f => f.key !== value)?.key ?? '');
                if (value === fundC) setFundC(funds.find(f => f.key !== value && f.key !== fundB)?.key ?? '');
              }}>
                {funds.map(fund => <option key={fund.key} value={fund.key}>{fund.schemeName} · {fund.amc}</option>)}
              </select>
            </label>
            <label>FUND B
              <select value={fundB} onChange={event => {
                  const value = event.target.value;
                  setFundB(value);
                  if (value === fundC) setFundC(funds.find(fund => fund.key !== fundA && fund.key !== value)?.key ?? '');
                }}>
                {optionsForB.map(fund => <option key={fund.key} value={fund.key}>{fund.schemeName} · {fund.amc}</option>)}
              </select>
            </label>
            {includeThird && (
              <label>FUND C
                <select value={fundC} onChange={event => setFundC(event.target.value)}>
                  {optionsForC.map(fund => <option key={fund.key} value={fund.key}>{fund.schemeName} · {fund.amc}</option>)}
                </select>
              </label>
            )}
            <button type="button" className="third-fund" onClick={() => {
              if (includeThird) setIncludeThird(false);
              else {
                setFundC(optionsForC[0]?.key ?? '');
                setIncludeThird(true);
              }
            }}>
              {includeThird ? <><X size={14} /> Remove third fund</> : <><Plus size={14} /> Add third fund</>}
            </button>
          </div>

          <div className="overlap-results">
            <article className="overlap-score">
              <small>WEIGHTED OVERLAP</small>
              <strong>{pct(overlapPercent)}</strong>
              <span>Sum of the lowest weight for every stock shared by all selected funds</span>
            </article>
            <article className="overlap-stat">
              <small>COMMON STOCKS</small>
              <strong>{overlapRows.length.toLocaleString('en-IN')}</strong>
              <span>ISIN-matched equity positions</span>
            </article>
            {selectedFunds.map(fund => (
              <article className="overlap-stat" key={fund.key}>
                <small>{fund.schemeName.toUpperCase()}</small>
                <strong>{fund.stockCount.toLocaleString('en-IN')}</strong>
                <span>{fund.asOf} · {fund.amc}</span>
              </article>
            ))}
          </div>

          <div className="overlap-table-head">
            <div><h4>Shared stock positions</h4><p>Sorted by contribution to the weighted overlap.</p></div>
            <div className="search-input"><Search size={15} /><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Filter stocks…" /></div>
          </div>
          <div className="table-wrap">
            <table>
              <thead><tr>
                <th>STOCK / ISIN</th>
                {selectedFunds.map((fund, index) => <th key={fund.key}>FUND {String.fromCharCode(65 + index)} WEIGHT</th>)}
                <th>OVERLAP CONTRIBUTION</th>
              </tr></thead>
              <tbody>
                {visibleRows.map(row => <tr key={row.isin}>
                  <td><b>{row.securityName}</b><small>{row.isin}</small></td>
                  {row.weights.map((weight, index) => <td key={index}>{pct(weight)}</td>)}
                  <td className="up"><b>{pct(row.contribution)}</b></td>
                </tr>)}
              </tbody>
            </table>
            {overlapRows.length === 0 && <p className="empty">These funds have no common ISIN-matched equity holdings in the current published datasets.</p>}
            {overlapRows.length > 0 && visibleRows.length === 0 && <p className="empty">No common stocks match this search.</p>}
          </div>
          <footer>Source: official monthly portfolio disclosures · Weighted overlap is a calculated metric, not a return forecast.</footer>
        </>
      )}
    </section>
  );
}
