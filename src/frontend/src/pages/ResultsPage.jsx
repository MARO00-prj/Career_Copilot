import { useCallback, useEffect, useState } from 'react';
import { ArrowRight, Download, Target, Coins, CheckSquare, BarChart3, Sparkles, TriangleAlert, Check, X } from 'lucide-react';
import { Link, useRouter } from '../lib/router.jsx';
import { useAppState } from '../context/AppStateContext.jsx';
import { APP_CONFIG } from '../config/env.js';
import { getAnalysisResult } from '../services/analysisApi.js';
import { formatAnalysisDate } from '../utils/analysisNormalizer.js';
import MARKET from '../config/marketMedians.json';
import { Alert, Card, Skeleton } from '../components/ui/index.js';
import { Bar, Chip, IconTile, PageHeader, matchLabel } from '../components/ui/Kit.jsx';

const egp = (n) => (Number.isFinite(n) ? `EGP ${Math.round(n).toLocaleString('en-US')}` : '—');
const BUCKETS = ['0–1 yrs', '1–3 yrs', '3–5 yrs', '5–8 yrs', '8+ yrs'];
const bucketOf = (y) => (y == null ? null : y <= 1 ? 0 : y <= 3 ? 1 : y <= 5 ? 2 : y <= 8 ? 3 : 4);

function Ring({ score }) {
  const r = 42;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative h-36 w-36 shrink-0">
      <svg viewBox="0 0 100 100" className="h-36 w-36 -rotate-90" role="img" aria-label={`Match score ${score} percent`}>
        <circle cx="50" cy="50" r={r} fill="none" stroke="#EEF2FF" strokeWidth="10" />
        <circle cx="50" cy="50" r={r} fill="none" stroke="#4F46E5" strokeWidth="10" strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c * (1 - score / 100)} />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-3xl font-extrabold">{score}%</span>
        <span className="text-xs text-slate-400">of 100</span>
      </div>
    </div>
  );
}

function CardHead({ icon, tone, title, sub, right }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <div className="flex items-center gap-3">
        <IconTile icon={icon} tone={tone} size={40} />
        <div>
          <h2 className="font-bold">{title}</h2>
          {sub && <p className="text-xs text-slate-400">{sub}</p>}
        </div>
      </div>
      {right}
    </div>
  );
}

export function ResultsPage({ routeId }) {
  const { authToken, analysesById, activeAnalysis, saveAnalysis } = useAppState();
  const { navigate } = useRouter();
  const targetId = routeId || activeAnalysis?.analysisId || null;
  const cached = targetId ? analysesById[targetId] : null;
  const [analysis, setAnalysis] = useState(cached || null);
  const [loading, setLoading] = useState(Boolean(targetId && !cached));
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    if (!targetId) return;
    setLoading(true);
    setError('');
    try {
      const a = await getAnalysisResult(targetId, { token: authToken, allowDemo: APP_CONFIG.enableDevDemo });
      setAnalysis(a);
      saveAnalysis(a);
    } catch (e) {
      setError(e?.message || 'Could not load this report.');
    } finally {
      setLoading(false);
    }
  }, [targetId, authToken, saveAnalysis]);

  useEffect(() => {
    if (cached) {
      setAnalysis(cached);
      setLoading(false);
    } else if (targetId) load();
  }, [targetId, cached, load]);

  if (!targetId) {
    return (
      <div>
        <PageHeader title="Your career report" subtitle="Run an analysis or open one from History." />
        <div className="flex gap-3">
          <Link to="/analyze" className="rounded-xl bg-brand-600 px-5 py-3 text-sm font-semibold text-white">New analysis</Link>
          <Link to="/history" className="rounded-xl border border-slate-300 bg-surface px-5 py-3 text-sm font-semibold">History</Link>
        </div>
      </div>
    );
  }
  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-12 w-80" />
        <div className="grid gap-6 lg:grid-cols-2"><Skeleton className="h-64" /><Skeleton className="h-64" /></div>
      </div>
    );
  }
  if (error || !analysis) {
    return <Alert variant="error" title="Report unavailable">{error || 'Not found.'}</Alert>;
  }

  const a = analysis;
  const id = encodeURIComponent(a.analysisId);
  const score = a.matchScore ?? 0;
  const matched = a.skills.matched || [];
  const gaps = (a.skills.gaps || []).map((g) => g.name);
  const total = matched.length + gaps.length;
  const coverage = a.jdCoverage ?? (total ? (matched.length / total) * 100 : 0);
  const s = a.salary;
  const span = s && s.max > s.min ? s.max - s.min : 1;
  const typicalPos = s ? ((s.average - s.min) / span) * 100 : 50;

  const series = MARKET[a.modelTitle] || MARKET._all;
  const hasTitleData = Boolean(MARKET[a.modelTitle]);
  const values = BUCKETS.map((b) => series[b] ?? MARKET._all[b]);
  const maxV = Math.max(...values);
  const mine = bucketOf(a.years);

  const subtitle = [a.jobTitle, a.location, a.level, a.createdAt && `analysed ${formatAnalysisDate(a.createdAt).replace(/,.*$/, '')}`]
    .filter(Boolean)
    .join(' · ');

  return (
    <div className="print:text-black">
      <PageHeader
        title="Your career report"
        subtitle={subtitle}
        actions={
          <>
            <button type="button" onClick={() => window.print()} className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-surface px-5 py-3 text-sm font-semibold hover:bg-slate-50 print:hidden">
              <Download className="h-4 w-4" aria-hidden="true" /> Download PDF
            </button>
            <Link to={`/prepare/${id}`} className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-3 text-sm font-semibold text-white shadow-[0_10px_24px_-10px_rgba(79,70,229,0.8)] hover:bg-brand-700 print:hidden">
              Open Application Copilot <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </>
        }
      />

      {a.isDemoData && <Alert variant="warning" title="Sample data" className="mb-5">This is a demo report, not a real prediction.</Alert>}
      {a.warnings.length > 0 && <Alert variant="info" className="mb-5">{a.warnings.join(' ')}</Alert>}

      <div className="grid gap-6 lg:grid-cols-[1.35fr_1fr]">
        {/* Job match */}
        <Card className="p-6">
          <CardHead icon={Target} tone="brand" title="Job match" sub="CV vs. job description"
            right={<Chip tone={score >= 75 ? 'matched' : score >= 50 ? 'brand' : 'partial'}>{a.matchLabel || matchLabel(score)}</Chip>} />
          <div className="mt-6 flex flex-col items-center gap-8 sm:flex-row">
            <Ring score={score} />
            <div className="w-full space-y-5">
              {[
                ['Skill match', score],
                ['Job requirements covered', Math.round(coverage)],
              ].map(([label, v]) => (
                <div key={label}>
                  <div className="mb-1.5 flex justify-between text-sm"><span className="text-slate-500">{label}</span><span className="font-semibold">{v}%</span></div>
                  <Bar value={v} />
                </div>
              ))}
              <p className="text-sm text-slate-500">
                You have <b className="text-ink">{matched.length}</b> of the <b className="text-ink">{total}</b> skills this job asks for.
              </p>
            </div>
          </div>
        </Card>

        {/* Salary */}
        <Card className="p-6">
          <CardHead icon={Coins} tone="amber" title="Expected salary" sub={`Monthly gross · ${s?.currency || 'EGP'}`}
            right={<span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-600">EgyTech 2024 model</span>} />
          {s ? (
            <>
              <p className="mt-5 flex flex-wrap items-baseline gap-2">
                <span className="text-4xl font-extrabold tracking-tight sm:text-5xl">{egp(s.average)}</span>
                <span className="text-sm text-slate-500">/ month typical</span>
              </p>
              <div className="relative mt-6 h-2.5 rounded-full bg-brand-50">
                <div className="absolute inset-y-0 left-[8%] right-[8%] rounded-full bg-[linear-gradient(90deg,#C7D2FE,#4F46E5,#C7D2FE)]" />
                <div className="absolute top-1/2 h-5 w-1.5 -translate-y-1/2 rounded-full bg-ink" style={{ left: `calc(8% + ${typicalPos * 0.84}%)` }} aria-hidden="true" />
              </div>
              <div className="mt-3 grid grid-cols-3 text-sm">
                <div><p className="text-xs text-slate-400">Min</p><p className="font-semibold">{egp(s.min)}</p></div>
                <div className="text-center"><p className="text-xs text-slate-400">Typical</p><p className="font-semibold">{egp(s.average)}</p></div>
                <div className="text-right"><p className="text-xs text-slate-400">Max</p><p className="font-semibold">{egp(s.max)}</p></div>
              </div>
              <div className="mt-5 flex items-start gap-2 rounded-xl bg-slate-100 p-3 text-xs text-slate-500">
                <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                Estimate from 2,100+ Egyptian tech salaries. Real offers depend on company size and negotiation.
              </div>
            </>
          ) : (
            <p className="mt-5 text-sm text-slate-500">No salary estimate was returned for this analysis.</p>
          )}
        </Card>

        {/* Skills */}
        <Card className="p-6">
          <CardHead icon={CheckSquare} tone="teal" title="Skills vs. job requirements" sub={`${matched.length} matched · ${gaps.length} missing`} />
          <p className="mt-6 text-xs font-bold tracking-widest text-[#0D9488] uppercase">Matched</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {matched.length ? matched.map((m) => <Chip key={m} tone="matched" icon={Check}>{m}</Chip>) : <span className="text-sm text-slate-400">None found yet</span>}
          </div>
          <p className="mt-6 text-xs font-bold tracking-widest text-[#E11D48] uppercase">Missing — required by this job</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {gaps.length ? gaps.map((g) => <Chip key={g} tone="missing" icon={X}>{g}</Chip>) : <span className="text-sm text-slate-400">Nothing missing — great fit.</span>}
          </div>
          {a.extraSkills.length > 0 && (
            <>
              <p className="mt-6 text-xs font-bold tracking-widest text-slate-400 uppercase">Also on your CV</p>
              <div className="mt-2 flex flex-wrap gap-2">{a.extraSkills.slice(0, 12).map((x) => <Chip key={x}>{x}</Chip>)}</div>
            </>
          )}
        </Card>

        {/* Market */}
        <Card className="p-6">
          <CardHead icon={BarChart3} tone="brand" title="Market for this role"
            sub={`Median monthly salary by years of experience${hasTitleData ? ` · ${a.modelTitle}` : ' · all tech roles'}`} />
          <div className="mt-6 flex h-52 items-end gap-3" role="img"
            aria-label={BUCKETS.map((b, i) => `${b}: EGP ${values[i]?.toLocaleString()}`).join('; ')}>
            {BUCKETS.map((b, i) => (
              <div key={b} className="flex flex-1 flex-col items-center gap-2">
                <span className="text-xs font-semibold text-slate-400">{values[i] ? `${Math.round(values[i] / 1000)}k` : ''}</span>
                <div className={`w-full rounded-t-lg ${i === mine ? 'bg-brand-600' : 'bg-brand-100'}`} style={{ height: `${((values[i] || 0) / maxV) * 150}px` }} />
              </div>
            ))}
          </div>
          <div className="mt-2 flex gap-3 border-t border-slate-200 pt-2">
            {BUCKETS.map((b, i) => <span key={b} className={`flex-1 text-center text-xs ${i === mine ? 'font-semibold text-ink' : 'text-slate-400'}`}>{b}</span>)}
          </div>
          <div className="mt-4 flex gap-5 text-xs text-slate-500">
            {mine != null && <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-brand-600" />You ({a.years} yrs)</span>}
            <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-brand-100" />Other levels</span>
          </div>
        </Card>
      </div>

      {/* Close the gap */}
      <div className="mt-6 flex flex-wrap items-center justify-between gap-4 rounded-[20px] bg-night px-6 py-5 text-white print:hidden">
        <div className="flex items-center gap-4">
          <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-white/10"><Sparkles className="h-5 w-5 text-brand-300" aria-hidden="true" /></span>
          <div>
            <p className="font-semibold">
              {gaps.length ? `Close the gap: learn ${gaps.slice(0, 2).join(' + ')} to raise your match` : 'Great fit — now prepare your application'}
            </p>
            <p className="text-xs text-slate-400">Your 6-week plan, cover letter and interview questions are one click away.</p>
          </div>
        </div>
        <button type="button" onClick={() => navigate(`/prepare/${id}?tab=plan`)} className="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-semibold text-ink hover:bg-slate-100">
          View my plan <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}
