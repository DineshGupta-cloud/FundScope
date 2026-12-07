import { useEffect, useMemo, useState } from 'react';

type NavRecord = {
  schemeCode: string;
  isinGrowth: string | null;
  isinDividendReinvestment: string | null;
  schemeName: string;
  nav: number;
  navDate: string;
};

type NavPayload = {
  source: string;
  sourceUrl: string;
  retrievedAt: string;
  recordCount: number;
  records: NavRecord[];
};

export default function NavExplorer() {
  const [payload, setPayload] = useState<NavPayload | null>(null);
  const [query, setQuery] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch(`${import.meta.env.BASE_URL}data/amfi-nav.json`)
      .then((response) => {
        if (!response.ok) throw new Error(`Dataset unavailable (HTTP ${response.status})`);
        return response.json() as Promise<NavPayload>;
      })
      .then(setPayload)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Unable to load NAV data'))
      .finally(() => setLoading(false));
  }, []);

  const filtered = useMemo(() => {
    if (!payload) return [];
    const normalized = query.trim().toLowerCase();
    const matches = normalized
      ? payload.records.filter((record) =>
          record.schemeName.toLowerCase().includes(normalized) ||
          record.schemeCode.includes(normalized) ||
          (record.isinGrowth ?? '').toLowerCase().includes(normalized) ||
          (record.isinDividendReinvestment ?? '').toLowerCase().includes(normalized)
        )
      : payload.records;
    return matches.slice(0, 12);
  }, [payload, query]);

  return (
    <section className="panel" style={{ marginTop: 24 }}>
      <div className="panel-head">
        <div>
          <div className="eyebrow">OFFICIAL MUTUAL FUND NAV</div>
          <h3>AMFI NAV explorer</h3>
          <p>Search scheme name, scheme code or ISIN.</p>
        </div>
        <span className="tag">{payload ? `${payload.recordCount.toLocaleString('en-IN')} schemes` : 'AMFI data'}</span>
      </div>

      <input
        aria-label="Search AMFI schemes"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        placeholder="Search e.g. HDFC Flexi Cap or INF179K..."
        style={{ width: '100%', boxSizing: 'border-box', margin: '12px 0 16px' }}
      />

      {loading && <p>Loading the latest published NAV dataset…</p>}
      {error && <p className="empty">{error}. Run the “Refresh AMFI NAV data” workflow in GitHub Actions.</p>}

      {payload && (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>SCHEME</th><th>SCHEME CODE</th><th>NAV (₹)</th><th>NAV DATE</th></tr>
              </thead>
              <tbody>
                {filtered.map((record) => (
                  <tr key={record.schemeCode}>
                    <td><b>{record.schemeName}</b><small>{record.isinGrowth ?? 'ISIN not supplied'}</small></td>
                    <td>{record.schemeCode}</td>
                    <td><b>{record.nav.toFixed(4)}</b></td>
                    <td>{record.navDate}</td>
                  </tr>
                ))}
                {filtered.length === 0 && <tr><td colSpan={4}>No matching scheme found.</td></tr>}
              </tbody>
            </table>
          </div>
          <footer>
            Showing up to 12 matches · Source: <a href={payload.sourceUrl} target="_blank" rel="noreferrer">AMFI</a>
            <span>Retrieved {new Date(payload.retrievedAt).toLocaleString('en-IN')}</span>
          </footer>
        </>
      )}
    </section>
  );
}
