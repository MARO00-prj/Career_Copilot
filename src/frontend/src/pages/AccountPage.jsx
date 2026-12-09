import { useEffect, useState } from 'react';
import { Check, FileText, Target, Coins, TrendingUp, ShieldCheck, ArrowRight, Briefcase, Gauge, MapPin, Laptop, Clock, User, Mail } from 'lucide-react';
import { Link, useRouter } from '../lib/router.jsx';
import { useAppState } from '../context/AppStateContext.jsx';
import { APP_CONFIG } from '../config/env.js';
import { MODEL_JOB_TITLES } from '../config/jobTitles.js';
import { listAnalysisHistory } from '../services/analysisApi.js';
import { loadPrefs, savePrefs } from '../lib/preferences.js';
import { getAuthStatusSummary } from '../services/authAdapter.js';
import { Alert, Card } from '../components/ui/index.js';
import { IconTile, PageHeader } from '../components/ui/Kit.jsx';

const initials = (n = '') => n.trim().split(/\s+/).slice(0, 2).map((p) => p[0]).join('').toUpperCase() || 'CC';

function Field({ id, label, icon: Icon, children }) {
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-sm font-semibold">{label}</label>
      <div className="relative">
        <Icon className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
        {children}
      </div>
    </div>
  );
}
const inputCls = 'w-full rounded-xl border border-slate-300 bg-surface py-3 pr-3 pl-10 text-sm text-ink focus:border-brand-600 focus:ring-2 focus:ring-brand-600/20 focus:outline-none disabled:bg-slate-50 disabled:text-slate-500';

export function AccountPage() {
  const { user, signOut, authToken } = useAppState();
  const { navigate } = useRouter();
  const auth = getAuthStatusSummary();
  const [profile, setProfile] = useState(() => loadPrefs().profile);
  const [saved, setSaved] = useState(false);
  const [stats, setStats] = useState(null);

  useEffect(() => {
    if (!APP_CONFIG.isApiConfigured || !user || user.isDevSession) return;
    listAnalysisHistory({ token: authToken })
      .then(({ items }) => {
        if (!items.length) return setStats({ count: 0 });
        const best = Math.max(...items.map((i) => i.matchScore ?? 0));
        const top = Math.max(...items.map((i) => i.salary?.average ?? 0));
        const byDate = [...items].sort((a, b) => new Date(a.createdAt) - new Date(b.createdAt));
        const delta = byDate.length > 1 ? (byDate.at(-1).matchScore ?? 0) - (byDate[0].matchScore ?? 0) : null;
        setStats({ count: items.length, best, top, delta });
      })
      .catch(() => setStats(null));
  }, [authToken, user]);

  const set = (k) => (e) => { setProfile({ ...profile, [k]: e.target.value }); setSaved(false); };
  const save = () => { savePrefs({ profile }); setSaved(true); };

  return (
    <div>
      <PageHeader
        title="Profile"
        subtitle="Your personal and career details — used to personalise every analysis."
        actions={
          <>
            <button type="button" onClick={() => { setProfile(loadPrefs().profile); setSaved(false); }} className="rounded-xl border border-slate-300 bg-surface px-5 py-3 text-sm font-semibold">Cancel</button>
            <button type="button" onClick={save} className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-3 text-sm font-semibold text-white shadow-[0_10px_24px_-10px_rgba(79,70,229,0.8)] hover:bg-brand-700">
              {saved && <Check className="h-4 w-4" aria-hidden="true" />} {saved ? 'Saved' : 'Save changes'}
            </button>
          </>
        }
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <div className="space-y-6">
          <Card className="flex flex-wrap items-center gap-5 p-6">
            <div className="flex h-20 w-20 items-center justify-center rounded-full bg-brand-50 text-2xl font-extrabold text-brand-600">{initials(user?.name)}</div>
            <div className="min-w-0 flex-1">
              <p className="text-xl font-bold">{user?.name || 'Guest'}</p>
              <p className="flex flex-wrap items-center gap-2 text-sm text-slate-500">
                {user?.email || 'Not signed in'}
                {user && !user.isDevSession && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#CCFBF1] px-2 py-0.5 text-xs font-semibold text-[#0F766E]"><Check className="h-3 w-3" aria-hidden="true" />Verified</span>
                )}
              </p>
              <p className="mt-0.5 text-xs text-slate-400">Signed in with {auth.label}</p>
            </div>
          </Card>

          <Card className="p-6">
            <h2 className="font-bold">Career details</h2>
            <p className="text-xs text-slate-400">Pre-fills New analysis so you don’t retype them every time. Saved on this device.</p>
            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              <Field id="pf-name" label="Full name" icon={User}><input id="pf-name" className={inputCls} value={user?.name || ''} disabled /></Field>
              <Field id="pf-email" label="Email" icon={Mail}><input id="pf-email" className={inputCls} value={user?.email || ''} disabled /></Field>
              <Field id="pf-cur" label="Current job title" icon={Briefcase}><input id="pf-cur" className={inputCls} value={profile.currentTitle} onChange={set('currentTitle')} placeholder="e.g. Data Analyst" /></Field>
              <Field id="pf-target" label="Target role" icon={Target}>
                <select id="pf-target" className={inputCls} value={profile.targetRole} onChange={set('targetRole')}>
                  <option value="">Choose a role</option>
                  {MODEL_JOB_TITLES.map((t) => <option key={t}>{t}</option>)}
                </select>
              </Field>
              <Field id="pf-level" label="Experience level" icon={Gauge}>
                <select id="pf-level" className={inputCls} value={profile.level} onChange={set('level')}>
                  <option value="">Choose</option>
                  {[['Junior', 'Junior'], ['Mid-Level', 'Mid-level'], ['Senior', 'Senior'], ['Lead', 'Lead / Staff']].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                </select>
              </Field>
              <Field id="pf-years" label="Years of experience" icon={Clock}><input id="pf-years" type="number" min="0" max="40" className={inputCls} value={profile.years} onChange={set('years')} /></Field>
              <Field id="pf-loc" label="Location" icon={MapPin}>
                <select id="pf-loc" className={inputCls} value={profile.location} onChange={set('location')}>
                  <option value="">Choose</option>
                  {['Cairo', 'Giza', 'Alexandria', 'Remote (Egypt)'].map((c) => <option key={c}>{c}</option>)}
                </select>
              </Field>
              <Field id="pf-work" label="Preferred work setting" icon={Laptop}>
                <select id="pf-work" className={inputCls} value={profile.workSetting} onChange={set('workSetting')}>
                  <option value="">Choose</option>
                  {['On-site', 'Hybrid', 'Remote'].map((c) => <option key={c}>{c}</option>)}
                </select>
              </Field>
            </div>
            <p className="mt-4 flex items-center gap-2 text-xs text-slate-400"><ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />Email is your sign-in ID and can’t be changed here. Change your password in Settings.</p>
          </Card>
        </div>

        <div className="space-y-6">
          <Card className="p-6">
            <h2 className="font-bold">Your progress</h2>
            <ul className="mt-4 space-y-4">
              {[
                [FileText, 'brand', 'Analyses', stats ? stats.count : '—'],
                [Target, 'teal', 'Best match', stats?.best != null ? `${stats.best}%` : '—'],
                [Coins, 'amber', 'Highest typical salary', stats?.top ? `EGP ${Math.round(stats.top).toLocaleString('en-US')}` : '—'],
                [TrendingUp, 'violet', 'Match improvement', stats?.delta != null ? `${stats.delta >= 0 ? '+' : ''}${stats.delta} pts` : '—'],
              ].map(([Icon, tone, k, v]) => (
                <li key={k} className="flex items-center gap-3">
                  <IconTile icon={Icon} tone={tone} size={36} />
                  <span className="flex-1 text-sm text-slate-500">{k}</span>
                  <span className="font-bold">{v}</span>
                </li>
              ))}
            </ul>
          </Card>
          <Card className="p-6">
            <h2 className="font-bold">Account</h2>
            <dl className="mt-4 space-y-3 text-sm">
              {[['Sign-in method', 'Email & password'], ['Provider', auth.configured ? 'Amazon Cognito' : 'Preview mode'], ['Data stored in', 'AWS · us-east-1']].map(([k, v]) => (
                <div key={k} className="flex justify-between"><dt className="text-slate-500">{k}</dt><dd className="font-medium">{v}</dd></div>
              ))}
            </dl>
            <Link to="/settings" className="mt-4 inline-flex items-center gap-1.5 text-sm font-semibold text-brand-600">Password &amp; privacy settings <ArrowRight className="h-4 w-4" aria-hidden="true" /></Link>
            {user && (
              <button type="button" onClick={() => { signOut(); navigate('/login'); }} className="mt-4 w-full rounded-xl py-2.5 text-sm font-semibold text-brand-600 hover:bg-brand-50">Sign out</button>
            )}
          </Card>
          {!APP_CONFIG.isApiConfigured && <Alert variant="info">API not connected — progress needs the live backend.</Alert>}
        </div>
      </div>
    </div>
  );
}
