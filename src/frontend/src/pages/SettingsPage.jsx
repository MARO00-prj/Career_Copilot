import { useState } from 'react';
import { Languages, SlidersHorizontal, Lock, TriangleAlert, X, Loader2 } from 'lucide-react';
import { useRouter } from '../lib/router.jsx';
import { useAppState } from '../context/AppStateContext.jsx';
import { APP_CONFIG } from '../config/env.js';
import { loadPrefs, savePrefs } from '../lib/preferences.js';
import { deleteAllUserData } from '../services/analysisApi.js';
import { cognitoChangePassword, cognitoDeleteUser } from '../services/cognitoAuth.js';
import { isCognitoMode } from '../services/authAdapter.js';
import { Alert, Card } from '../components/ui/index.js';
import { IconTile, PageHeader } from '../components/ui/Kit.jsx';

function Head({ icon, tone = 'brand', title, text }) {
  return (
    <div className="flex items-center gap-3">
      <IconTile icon={icon} tone={tone} size={40} />
      <div>
        <h2 className="font-bold">{title}</h2>
        <p className="text-xs text-slate-400">{text}</p>
      </div>
    </div>
  );
}

function Radio({ on }) {
  return <span className={`h-[18px] w-[18px] shrink-0 rounded-full border ${on ? 'border-[5px] border-brand-600' : 'border-[1.5px] border-slate-300'} bg-surface`} aria-hidden="true" />;
}

function strength(p) {
  let s = 0;
  if (p.length >= 8) s++;
  if (/[a-z]/.test(p) && /[A-Z]/.test(p)) s++;
  if (/\d/.test(p)) s++;
  if (p.length >= 12 || /[^A-Za-z0-9]/.test(p)) s++;
  return s;
}

const pwCls = 'w-full rounded-xl border border-slate-300 bg-surface py-3 pr-3 pl-10 text-sm focus:border-brand-600 focus:ring-2 focus:ring-brand-600/20 focus:outline-none';

export function SettingsPage() {
  const { authToken, signOut, removeAnalyses, user } = useAppState();
  const { navigate } = useRouter();
  const [prefs, setPrefs] = useState(loadPrefs);
  const [pw, setPw] = useState({ current: '', next: '', confirm: '' });
  const [pwState, setPwState] = useState({ busy: false, msg: '', ok: false });
  const [confirmText, setConfirmText] = useState('');
  const [del, setDel] = useState({ busy: false, msg: '' });
  const cognito = isCognitoMode() && user && !user.isDevSession;

  const update = (patch) => setPrefs(savePrefs(patch));
  const score = strength(pw.next);

  const changePassword = async (e) => {
    e.preventDefault();
    if (pw.next !== pw.confirm) return setPwState({ busy: false, ok: false, msg: 'The new passwords don’t match.' });
    if (score < 3) return setPwState({ busy: false, ok: false, msg: 'Use 8+ characters with upper-case, lower-case letters and a number.' });
    setPwState({ busy: true, msg: '', ok: false });
    try {
      await cognitoChangePassword(pw.current, pw.next);
      setPw({ current: '', next: '', confirm: '' });
      setPwState({ busy: false, ok: true, msg: 'Password updated.' });
    } catch (err) {
      setPwState({ busy: false, ok: false, msg: err?.message || 'Could not change the password.' });
    }
  };

  const deleteAccount = async () => {
    if (confirmText.trim() !== 'DELETE') return;
    setDel({ busy: true, msg: '' });
    try {
      if (APP_CONFIG.isApiConfigured) await deleteAllUserData({ token: authToken });
      removeAnalyses(null);
      await cognitoDeleteUser();
      signOut();
      navigate('/');
    } catch (err) {
      setDel({ busy: false, msg: err?.message || 'Could not delete the account.' });
    }
  };

  return (
    <div>
      <PageHeader title="Settings" subtitle="Language, appearance, and how your account and data are protected." />
      <div className="grid gap-6 lg:grid-cols-[1fr_440px]">
        <div className="space-y-6">
          <Card className="p-6">
            <Head icon={Languages} title="Language" text="The language the AI Copilot writes in." />
            <div className="mt-5 grid gap-3 sm:grid-cols-2" role="radiogroup" aria-label="AI language">
              {[['en', 'English', 'Default · left-to-right'], ['ar', 'العربية', 'Arabic · right-to-left']].map(([v, t, sub]) => {
                const on = prefs.aiLanguage === v;
                return (
                  <button key={v} type="button" role="radio" aria-checked={on} onClick={() => update({ aiLanguage: v })}
                    className={`flex items-center gap-3 rounded-2xl border p-4 text-left ${on ? 'border-[1.5px] border-brand-600 bg-brand-50' : 'border-slate-200 bg-surface'}`}>
                    <Radio on={on} />
                    <span><span className="block font-bold" lang={v}>{t}</span><span className="text-xs text-slate-400">{sub}</span></span>
                  </button>
                );
              })}
            </div>
            <p className="mt-4 text-xs text-slate-400">Cover letters, interview questions and learning plans will be written in this language. The menus stay in English for now.</p>
          </Card>

          <Card className="p-6">
            <Head icon={SlidersHorizontal} title="Appearance mode" text="Choose how Career Copilot looks on this device." />
            <div className="mt-5 grid gap-3 sm:grid-cols-3" role="radiogroup" aria-label="Appearance">
              {[['light', 'Light'], ['dark', 'Dark'], ['system', 'System']].map(([v, label]) => {
                const on = prefs.theme === v;
                return (
                  <button key={v} type="button" role="radio" aria-checked={on} onClick={() => update({ theme: v })}
                    className={`rounded-2xl border p-3 text-left ${on ? 'border-[1.5px] border-brand-600 bg-brand-50' : 'border-slate-200 bg-surface'}`}>
                    <span className="relative flex h-20 gap-1.5 overflow-hidden rounded-xl border border-slate-200 p-2" style={{ background: v === 'dark' ? '#0B1026' : '#F6F7FB' }} aria-hidden="true">
                      {v === 'system' && <span className="absolute inset-y-0 right-0 w-1/2 bg-[#0B1026]" />}
                      <span className="relative w-6 rounded-md" style={{ background: v === 'dark' ? '#151B3B' : '#FFFFFF' }} />
                      <span className="relative flex flex-1 flex-col gap-1.5">
                        <span className="h-2 w-10 rounded bg-[#4F46E5]" />
                        <span className="h-4 rounded" style={{ background: v === 'dark' ? '#151B3B' : '#FFFFFF' }} />
                        <span className="h-4 rounded" style={{ background: v === 'dark' ? '#151B3B' : '#FFFFFF' }} />
                      </span>
                    </span>
                    <span className="mt-3 flex items-center gap-2 text-sm font-semibold"><Radio on={on} />{label}</span>
                  </button>
                );
              })}
            </div>
            <p className="mt-4 text-xs text-slate-400">System follows your device setting automatically.</p>
          </Card>
        </div>

        <div className="space-y-4">
          <p className="text-xs font-bold tracking-widest text-slate-400 uppercase">Privacy &amp; security</p>
          <Card className="p-6">
            <Head icon={Lock} title="Change password" text="Use 8+ characters with upper-case, lower-case letters and a number." />
            {!cognito ? (
              <p className="mt-4 text-sm text-slate-500">Sign in with your account to change the password.</p>
            ) : (
              <form onSubmit={changePassword} className="mt-5 space-y-3">
                {[['current', 'Current password', 'current-password'], ['next', 'New password', 'new-password'], ['confirm', 'Confirm new password', 'new-password']].map(([k, l, ac]) => (
                  <div key={k}>
                    <label htmlFor={`pw-${k}`} className="mb-1.5 block text-sm font-semibold">{l}</label>
                    <div className="relative">
                      <Lock className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
                      <input id={`pw-${k}`} type="password" autoComplete={ac} className={pwCls} value={pw[k]} onChange={(e) => setPw({ ...pw, [k]: e.target.value })} required />
                    </div>
                  </div>
                ))}
                {pw.next && (
                  <div className="flex items-center gap-2" aria-live="polite">
                    {[0, 1, 2, 3].map((i) => <span key={i} className={`h-1.5 flex-1 rounded-full ${i < score ? 'bg-[#0D9488]' : 'bg-slate-200'}`} />)}
                    <span className="text-xs font-semibold text-[#0D9488]">{['Too weak', 'Weak', 'Fair', 'Good', 'Strong'][score]}</span>
                  </div>
                )}
                {pwState.msg && <Alert variant={pwState.ok ? 'success' : 'error'}>{pwState.msg}</Alert>}
                <button type="submit" disabled={pwState.busy} className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-3 text-sm font-semibold text-white disabled:opacity-60">
                  {pwState.busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />} Update password
                </button>
              </form>
            )}
          </Card>

          <div className="rounded-[20px] border border-[#E11D48] bg-[#FFE4E6] p-6 dark:border-[#9F1239] dark:bg-[#2A0F1E]">
            <Head icon={TriangleAlert} tone="rose" title="Delete account" text="Permanently deletes your account, all analyses and every uploaded CV." />
            <ul className="mt-4 space-y-1.5 text-sm text-slate-600">
              {['Your sign-in account (Amazon Cognito)', 'All saved analyses & reports (DynamoDB)', 'All uploaded CV files (Amazon S3)'].map((t) => (
                <li key={t} className="flex items-center gap-2"><X className="h-3.5 w-3.5 text-[#E11D48]" aria-hidden="true" />{t}</li>
              ))}
            </ul>
            <label htmlFor="del-confirm" className="mt-4 mb-1.5 block text-sm font-semibold">Type DELETE to confirm</label>
            <input id="del-confirm" value={confirmText} onChange={(e) => setConfirmText(e.target.value)} disabled={!cognito}
              className="w-full rounded-xl border border-slate-300 bg-surface px-3.5 py-3 text-sm focus:border-[#E11D48] focus:outline-none" />
            {del.msg && <Alert variant="error" className="mt-3">{del.msg}</Alert>}
            <button type="button" onClick={deleteAccount} disabled={!cognito || confirmText.trim() !== 'DELETE' || del.busy}
              className="mt-3 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#E11D48] py-3 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50">
              {del.busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <TriangleAlert className="h-4 w-4" aria-hidden="true" />} Delete my account permanently
            </button>
            <p className="mt-2 text-xs text-slate-500">This can’t be undone. The button stays disabled until you type DELETE.</p>
          </div>
        </div>
      </div>
    </div>
  );
}
