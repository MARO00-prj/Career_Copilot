import { useEffect, useMemo, useState } from 'react';
import { FileText, Target, Coins, TrendingUp, Search, Briefcase, ArrowRight, Trash2, Plus, FlaskConical } from 'lucide-react';
import { Link } from '../lib/router.jsx';
import { useAppState } from '../context/AppStateContext.jsx';
import { APP_CONFIG } from '../config/env.js';
import { deleteAnalysis, listAnalysisHistory } from '../services/analysisApi.js';
import { Alert, Card, Skeleton } from '../components/ui/index.js';
import { IconTile, PageHeader, matchColor } from '../components/ui/Kit.jsx';

const fmtDate = (iso) => {
  const d = iso ? new Date(iso) : null;
  return d && !Number.isNaN(d.getTime()) ? d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '—';
};
const num = (n) => (Number.isFinite(n) ? Math.round(n).toLocaleString('en-US') : '—');

function Stat({ icon, tone, label, value, note }) {
  return (
    <Card className="flex items-center gap-4 p-5">
      <IconTile icon={icon} tone={tone} size={48} />
      <div className="min-w-0">
        <p className="text-xs text-slate-400">{label}</p>
        <p className="flex flex-wrap items-baseline gap-x-2 truncate">
          <span className="text-2xl font-extrabold tracking-tight">{value}</span>
          {note && <span className="truncate text-xs text-slate-500">{note}</span>}
        </p>
      </div>
    </Card>
  );
}

export function HistoryPage() {
  const { authToken, removeAnalyses } = useAppState();
  const [state, setState] = useState({ loading: true, configured: true, isDemoData: false, items: [] });
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('all');
  const [confirmId, setConfirmId] = useState(null);
  const [demo, setDemo] = useState(false);

  useEffect(() => {
    let alive = true;
    (async () => {
      setState((s) => ({ ...s, loading: true }));
      try {
        const res = await listAnalysisHistory({ token: authToken, useDemoMode: demo });
        if (alive) setState({ loading: false, ...res });
      } catch (e) {
        if (alive) {
          setError(e?.message || 'Could not load your history.');
          setState((s) => ({ ...s, loading: false }));
        }
      }
    })();
    return () => { alive = false; };
  }, [authToken, demo]);

  const items = state.items;
  const stats = useMemo(() => {
    if (!items.length) return null;
    const now = new Date();
    const thisMonth = items.filter((i) => { const d = new Date(i.createdAt); return d.getMonth() === now.getMonth() && d.getFullYear() === now.getFullYear(); }).length;
    const best = items.reduce((b, i) => ((i.matchScore ?? -1) > (b.matchScore ?? -1) ? i : b), items[0]);
    const top = items.reduce((b, i) => ((i.salary?.average ?? -1) > (b.salary?.average ?? -1) ? i : b), items[0]);
    const byDate = [...items].filter((i) => i.matchScore != null).sort((x, y) => new Date(x.createdAt) - new Date(y.createdAt));
    const delta = byDate.length > 1 ? byDate[byDate.length - 1].matchScore - byDate[0].matchScore : null;
    return { thisMonth, best, top, delta };
  }, [items]);

  const shown = items.filter((i) => {
    if (query && !(i.jobTitle || '').toLowerCase().includes(query.toLowerCase())) return false;
    if (filter === 'strong') return (i.matchScore ?? 0) >= 75;
    if (filter === 'work') return (i.matchScore ?? 0) < 50;
    return true;
  });

  const remove = async (id) => {
    if (confirmId !== id) { setConfirmId(id); return; }
    try {
      await deleteAnalysis(id, { token: authToken });
      removeAnalyses([id]);
      setState((s) => ({ ...s, items: s.items.filter((i) => i.analysisId !== id) }));
    } catch (e) {
      setError(e?.message || 'Could not delete this analysis.');
    } finally {
      setConfirmId(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="History"
        subtitle="All your past analyses — reopen any report."
        actions={
          <Link to="/analyze" className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-3 text-sm font-semibold text-white shadow-[0_10px_24px_-10px_rgba(79,70,229,0.8)] hover:bg-brand-700">
            <Plus className="h-4 w-4" aria-hidden="true" /> New analysis
          </Link>
        }
      />
      {error && <Alert variant="error" className="mb-5">{error}</Alert>}
      {state.isDemoData && <Alert variant="warning" className="mb-5">Sample history — not real data.</Alert>}

      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat icon={FileText} tone="brand" label="Analyses" value={items.length} note={stats ? `${stats.thisMonth} this month` : ''} />
        <Stat icon={Target} tone="teal" label="Best match" value={stats?.best?.matchScore != null ? `${stats.best.matchScore}%` : '—'} note={stats?.best?.jobTitle} />
        <Stat icon={Coins} tone="amber" label="Highest typical salary" value={stats?.top?.salary?.average ? `EGP ${num(stats.top.salary.average)}` : '—'} note="/ month" />
        <Stat icon={TrendingUp} tone="violet" label="Match improvement" value={stats?.delta != null ? `${stats.delta >= 0 ? '+' : ''}${stats.delta} pts` : '—'} note={stats?.delta != null ? 'since first CV' : 'after 2+ analyses'} />
      </div>

      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-4 p-6">
          <div className="relative w-full max-w-sm">
            <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
            <label htmlFor="hsearch" className="sr-only">Search job titles</label>
            <input id="hsearch" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search job titles…"
              className="w-full rounded-xl border border-slate-300 bg-surface py-3 pr-3 pl-10 text-sm focus:border-brand-600 focus:ring-2 focus:ring-brand-600/20 focus:outline-none" />
          </div>
          <div className="flex gap-2" role="radiogroup" aria-label="Filter">
            {[['all', 'All'], ['strong', 'Strong match'], ['work', 'Needs work']].map(([id, l]) => (
              <button key={id} type="button" role="radio" aria-checked={filter === id} onClick={() => setFilter(id)}
                className={`rounded-full border px-4 py-2 text-sm font-medium ${filter === id ? 'border-brand-600 bg-brand-50 text-brand-600' : 'border-slate-300 text-slate-600 hover:bg-slate-50'}`}>{l}</button>
            ))}
          </div>
        </div>

        {state.loading ? (
          <div className="space-y-3 p-6 pt-0">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-16" />)}</div>
        ) : !state.configured && !state.isDemoData ? (
          <div className="p-10 text-center text-sm text-slate-500">
            History needs the live API.{' '}
            {APP_CONFIG.enableDevDemo && (
              <button type="button" onClick={() => setDemo(true)} className="inline-flex items-center gap-1 font-semibold text-brand-600"><FlaskConical className="h-4 w-4" aria-hidden="true" />Show sample history</button>
            )}
          </div>
        ) : shown.length === 0 ? (
          <div className="p-12 text-center">
            <p className="font-semibold">{items.length ? 'No analyses match this filter' : 'No analyses yet'}</p>
            <p className="mt-1 text-sm text-slate-500">{items.length ? 'Try another search or filter.' : 'Your reports will appear here after your first analysis.'}</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead className="bg-slate-50 text-[11px] font-bold tracking-widest text-slate-400 uppercase">
                <tr>
                  <th className="px-6 py-4">Job</th>
                  <th className="px-4 py-4">Date</th>
                  <th className="px-4 py-4">Match</th>
                  <th className="px-4 py-4">Salary range (EGP / month)</th>
                  <th className="px-6 py-4"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {shown.map((i) => (
                  <tr key={i.analysisId} className="hover:bg-slate-50/60">
                    <td className="px-6 py-4">
                      <div className="flex items-center gap-3">
                        <IconTile icon={Briefcase} tone="slate" size={40} />
                        <div>
                          <p className="font-semibold">{i.jobTitle || 'Role analysis'}</p>
                          <p className="text-xs text-slate-400">{[i.location, i.level].filter(Boolean).join(' · ') || '—'}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-4 text-slate-600">{fmtDate(i.createdAt)}</td>
                    <td className="px-4 py-4">
                      {i.matchScore != null ? (
                        <div className="flex items-center gap-3">
                          <div className="h-2 w-28 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full" style={{ width: `${i.matchScore}%`, background: matchColor(i.matchScore) }} /></div>
                          <span className="font-semibold">{i.matchScore}%</span>
                        </div>
                      ) : '—'}
                    </td>
                    <td className="px-4 py-4 text-slate-600">{i.salary ? `${num(i.salary.min)} – ${num(i.salary.max)}` : '—'}</td>
                    <td className="px-6 py-4">
                      <div className="flex items-center justify-end gap-3">
                        <Link to={`/results/${encodeURIComponent(i.analysisId)}`} className="inline-flex items-center gap-1.5 font-semibold text-brand-600 hover:text-brand-700">
                          Open report <ArrowRight className="h-4 w-4" aria-hidden="true" />
                        </Link>
                        {!state.isDemoData && (
                          <button type="button" onClick={() => remove(i.analysisId)}
                            className={`inline-flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs font-semibold ${confirmId === i.analysisId ? 'bg-[#FFE4E6] text-[#BE123C]' : 'text-slate-400 hover:bg-slate-100 hover:text-[#BE123C]'}`}
                            aria-label={confirmId === i.analysisId ? 'Confirm delete' : `Delete ${i.jobTitle || 'analysis'}`}>
                            <Trash2 className="h-4 w-4" aria-hidden="true" />{confirmId === i.analysisId && 'Confirm'}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
