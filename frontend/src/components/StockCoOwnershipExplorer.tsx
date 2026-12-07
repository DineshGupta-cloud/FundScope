import { useEffect, useMemo, useState } from 'react';
import { ArrowLeftRight, Search } from 'lucide-react';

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
  fundCount: number;
  funds: FundPosition[];
};
type ReverseIndex = { generatedAt: string; stocks: StockRecord[] };
type SharedFund = {
  key: string;
  amc: string;
  schemeName: string;
  weightA: number;
  weightB: number;
  combinedWeight: number;
  asOfA: string;
  asOfB: string;
};

const pct = (value: number) => value.toFixed(2) + '%';

export default function StockCoOwnershipExplorer() {
  const [stocks, setStocks] = useState<StockRecord[]>([]);
  const [stockA, setStockA] = useState('');
  const [stockB, setStockB] = useState('');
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
        if (!Array.isArray(payload.stocks) || payload.stocks.length < 2) throw new Error('At least two indexed stocks are required.');
        setStocks(payload.stocks);
        setStockA(payload.stocks[0].isin);
        setStockB(payload.stocks[1].isin);
      })
      .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : 'Unable to load stock comparison data.'))
      .finally(() => setLoading(false));
  }, []);

  const selectedA = stocks.find(stock => stock.isin === stockA);
  const selectedB = stocks.find(stock => stock.isin === stockB);

  const sharedFunds = useMemo(() => {
    if (!selectedA || !selectedB || selectedA.isin === selectedB.isin) return [];
    const byKey = new Map<string, FundPosition>();
    selectedA.funds.forEach(fund => byKey.set(fund.amc + '::' + fund.schemeCode, fund));
    const rows: SharedFund[] = [];
    selectedB.funds.forEach(fundB => {
      const key = fundB.amc + '::' + fundB.schemeCode;
      const fundA = byKey.get(key);
      if (!fundA || fundA.weightPercent == null || fundB.weightPercent == null) return;
      rows.push({
        key,
        amc: fundA.amc,
        schemeName: fundA.schemeName,
        weightA: fundA.weightPercent,
        weightB: fundB.weightPercent,
        combinedWeight: fundA.weightPercent + fundB.weightPercent,
        asOfA: fundA.asOf,
        asOfB: fundB.asOf,
      });
    });
    return rows.sort((a, b) => b.combinedWeight - a.combinedWeight || a.schemeName.localeCompare(b.schemeName));
  }, [selectedA, selectedB]);

  const visibleFunds = useMemo(() => {
    const term = query.trim().toLowerCase();
    return sharedFunds.filter(fund => !term || fund.schemeName.toLowerCase().includes(term) || fund.amc.toLowerCase().includes(term));
  }, [sharedFunds, query]);

  const sameStock = stockA && stockA === stockB;

  return (
    <section className="panel stock-pair-panel" id="stock-coownership">
      <div className="panel-head">
        <div>
          <div className="eyebrow"><ArrowLeftRight size={14} /> STOCK CO-OWNERSHIP</div>
          <h3>Which funds hold both stocks?</h3>
          <p>Find schemes that disclose positions in both selected companies.</p>
        </div>
        <span className="tag">Reverse holdings</span>
      </div>

      {loading && <p>Loading indexed stocks…</p>}
      {error && !loading && <p className="empty">{error}</p>}

      {!loading && !error && (
        <>
          <div className="stock-pair-selectors">
            <label>STOCK A
              <select value={stockA} onChange={event => setStockA(event.target.value)}>
                {stocks.map(stock => <option key={stock.isin} value={stock.isin}>{stock.securityName} · {stock.isin}</option>)}
              </select>
            </label>
            <button type="button" className="swap-stocks" aria-label="Swap selected stocks" onClick={() => {
              setStockA(stockB);
              setStockB(stockA);
            }}><ArrowLeftRight size={16} /></button>
            <label>STOCK B
              <select value={stockB} onChange={event => setStockB(event.target.value)}>
                {stocks.map(stock => <option key={stock.isin} value={stock.isin}>{stock.securityName} · {stock.isin}</option>)}
              </select>
            </label>
          </div>

          {sameStock ? <p className="empty">Choose two different stocks to compare their fund holders.</p> : (
            <>
              <div className="stock-pair-summary">
                <article><small>FUNDS HOLDING BOTH</small><strong>{sharedFunds.length.toLocaleString('en-IN')}</strong></article>
                <article><small>STOCK A HOLDERS</small><strong>{selectedA?.fundCount.toLocaleString('en-IN') ?? '—'}</strong></article>
                <article><small>STOCK B HOLDERS</small><strong>{selectedB?.fundCount.toLocaleString('en-IN') ?? '—'}</strong></article>
                <article><small>TOP COMBINED WEIGHT</small><strong>{sharedFunds.length ? pct(sharedFunds[0].combinedWeight) : '—'}</strong></article>
              </div>

              <div className="stock-pair-table-head">
                <div><h4>Funds holding both stocks</h4><p>Ranked by the sum of their two disclosed portfolio weights.</p></div>
                <div className="search-input"><Search size={15} /><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Filter funds…" /></div>
              </div>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>FUND / AMC</th><th>{selectedA?.securityName.toUpperCase()} WEIGHT</th><th>{selectedB?.securityName.toUpperCase()} WEIGHT</th><th>COMBINED WEIGHT</th><th>REPORTING DATES</th></tr></thead>
                  <tbody>{visibleFunds.map(fund => <tr key={fund.key}>
                    <td><b>{fund.schemeName}</b><small>{fund.amc}</small></td>
                    <td>{pct(fund.weightA)}</td>
                    <td>{pct(fund.weightB)}</td>
                    <td className="up"><b>{pct(fund.combinedWeight)}</b></td>
                    <td>{fund.asOfA} / {fund.asOfB}</td>
                  </tr>)}</tbody>
                </table>
                {sharedFunds.length === 0 && <p className="empty">No published scheme currently holds both selected stocks.</p>}
                {sharedFunds.length > 0 && visibleFunds.length === 0 && <p className="empty">No funds match this search.</p>}
              </div>
              <footer>Only schemes present in both published holdings records are included. Combined weight is descriptive, not a forecast.</footer>
            </>
          )}
        </>
      )}
    </section>
  );
}
