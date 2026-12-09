import { useEffect, useRef, useState } from 'react';
import {
  Check, FileText, UploadCloud, Coins, Target, TrendingUp, Sparkles, Lock, ArrowRight,
  Briefcase, MapPin, Gauge, Loader2, FlaskConical, Building2, Laptop,
} from 'lucide-react';
import { useRouter } from '../lib/router.jsx';
import { useAppState } from '../context/AppStateContext.jsx';
import { APP_CONFIG } from '../config/env.js';
import { MODEL_JOB_TITLES } from '../config/jobTitles.js';
import { analyzeFit, uploadCv } from '../services/analysisApi.js';
import { createDemoAnalysis } from '../services/demoFixtures.js';
import { validateCvFile, validateJobDescription } from '../utils/validation.js';
import { loadPrefs } from '../lib/preferences.js';
import { Alert, Card } from '../components/ui/index.js';
import { IconTile, PageHeader } from '../components/ui/Kit.jsx';

const LEVELS = [['Junior', 'Junior (0–2 yrs)'], ['Mid-Level', 'Mid-level (2–5 yrs)'], ['Senior', 'Senior (5+ yrs)'], ['Lead', 'Lead / Staff']];
const CITIES = ['Cairo', 'Giza', 'Alexandria', 'Remote (Egypt)'];
const MAX_JD = 5000;

const WHAT_YOU_GET = [
  { icon: Coins, tone: 'amber', title: 'Salary range', text: 'Min · typical · max in EGP/month' },
  { icon: Target, tone: 'brand', title: 'Match score', text: '0–100% fit with this job' },
  { icon: TrendingUp, tone: 'teal', title: 'Skill gaps', text: 'What to learn next' },
  { icon: Sparkles, tone: 'violet', title: 'Application copilot', text: 'Cover letter & interview prep' },
];

const ANALYZE_STEPS = ['Reading your CV', 'Matching your skills to the job', 'Estimating your salary in EGP', 'Saving your report'];

function Stepper({ step }) {
  const items = ['Upload CV', 'Target job', 'Review & analyze'];
  return (
    <ol className="mb-7 flex items-center gap-3" aria-label="Progress">
      {items.map((label, i) => {
        const n = i + 1;
        const done = step > n;
        const active = step === n;
        return (
          <li key={label} className="flex flex-1 items-center gap-3 last:flex-none">
            <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
              done ? 'bg-brand-600 text-white' : active ? 'bg-brand-600 text-white' : 'border border-slate-300 text-slate-400'
            }`}>
              {done ? <Check className="h-4 w-4" aria-hidden="true" /> : n}
            </span>
            <span className={`text-sm font-semibold whitespace-nowrap ${done || active ? 'text-ink' : 'text-slate-400'}`} aria-current={active ? 'step' : undefined}>
              {label}
            </span>
            {n < 3 && <span className={`h-0.5 flex-1 rounded-full ${done ? 'bg-brand-600' : 'bg-slate-200'}`} aria-hidden="true" />}
          </li>
        );
      })}
    </ol>
  );
}

function Select({ id, label, icon: Icon, value, onChange, children, disabled }) {
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-sm font-semibold text-ink">{label}</label>
      <div className="relative">
        <Icon className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
        <select
          id={id}
          value={value}
          disabled={disabled}
          onChange={onChange}
          className="w-full appearance-none rounded-xl border border-slate-300 bg-surface py-3 pr-8 pl-10 text-sm text-ink focus:border-brand-600 focus:ring-2 focus:ring-brand-600/20 focus:outline-none"
        >
          {children}
        </select>
      </div>
    </div>
  );
}

function AnalyzingView({ title, fileName }) {
  const [step, setStep] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setStep((s) => Math.min(s + 1, ANALYZE_STEPS.length - 1)), 2500);
    return () => clearInterval(t);
  }, []);
  return (
    <div className="flex min-h-[70vh] items-center justify-center">
      <Card className="w-full max-w-lg p-10 text-center">
        <div className="relative mx-auto h-24 w-24">
          <div className="absolute inset-0 animate-spin rounded-full border-[6px] border-brand-100 border-t-brand-600" />
          <img src="/logo.png" alt="" className="absolute inset-3 h-18 w-18 rounded-full" />
        </div>
        <h1 className="mt-7 text-2xl font-extrabold tracking-tight">Analyzing your CV…</h1>
        <p className="mt-1.5 text-sm text-slate-500">
          {fileName} · {title || 'Target job'}
        </p>
        <ul className="mt-7 space-y-3 text-left" aria-live="polite">
          {ANALYZE_STEPS.map((s, i) => (
            <li key={s} className="flex items-center gap-3 text-sm">
              {i < step ? (
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#CCFBF1] text-[#0D9488]"><Check className="h-3.5 w-3.5" aria-hidden="true" /></span>
              ) : i === step ? (
                <Loader2 className="h-6 w-6 animate-spin text-brand-600" aria-hidden="true" />
              ) : (
                <span className="h-6 w-6 rounded-full border border-slate-300" aria-hidden="true" />
              )}
              <span className={i <= step ? 'font-semibold text-ink' : 'text-slate-400'}>{s}</span>
            </li>
          ))}
        </ul>
        <p className="mt-7 text-xs text-slate-400">The first run after a quiet period can take a little longer while AWS warms up.</p>
      </Card>
    </div>
  );
}

export function NewAnalysisPage() {
  const { authToken, saveAnalysis } = useAppState();
  const { navigate } = useRouter();
  const prefs = loadPrefs().profile;
  const fileInput = useRef(null);

  const [cvFile, setCvFile] = useState(null);
  const [cvRef, setCvRef] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [jobTitle, setJobTitle] = useState(MODEL_JOB_TITLES.includes(prefs.targetRole) ? prefs.targetRole : '');
  const [level, setLevel] = useState(prefs.level || '');
  const [city, setCity] = useState(prefs.location || 'Cairo');
  const [workArrangement, setWorkArrangement] = useState(prefs.workSetting || '');
  const [companySize, setCompanySize] = useState('');
  const [jobDescription, setJobDescription] = useState('');
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState('');

  const jdCheck = validateJobDescription(jobDescription);
  const step = analyzing ? 3 : cvRef ? 2 : 1;
  const canAnalyze = Boolean(cvRef) && jdCheck.valid && !uploading;

  const handleFile = async (file) => {
    setError('');
    const check = validateCvFile(file);
    if (!check.valid) {
      setError(check.error);
      return;
    }
    setCvFile(file);
    setCvRef(null);
    if (!APP_CONFIG.isApiConfigured) return;
    setUploading(true);
    try {
      setCvRef(await uploadCv(file, { token: authToken }));
    } catch (err) {
      setError(err?.message || 'Could not upload the CV.');
      setCvFile(null);
    } finally {
      setUploading(false);
    }
  };

  const handleAnalyze = async () => {
    if (!canAnalyze) {
      if (!jdCheck.valid) setError(jdCheck.error);
      return;
    }
    setError('');
    setAnalyzing(true);
    try {
      const outcome = await analyzeFit({
        cvRef,
        jobDescription: jdCheck.trimmed,
        context: { jobTitle, experienceLevel: level, location: city, workArrangement, companySize },
        token: authToken,
      });
      saveAnalysis(outcome.analysis, jdCheck.trimmed);
      navigate(`/results/${encodeURIComponent(outcome.analysis.analysisId)}`);
    } catch (err) {
      setError(err?.message || 'The analysis failed. Please try again.');
      setAnalyzing(false);
    }
  };

  const handleDemo = () => {
    const demo = createDemoAnalysis({ jobTitle: jobTitle || undefined, location: city || undefined });
    saveAnalysis(demo, jobDescription);
    navigate(`/results/${encodeURIComponent(demo.analysisId)}`);
  };

  if (analyzing) return <AnalyzingView title={jobTitle} fileName={cvFile?.name} />;

  const words = cvRef?.cvText ? cvRef.cvText.split(/\s+/).filter(Boolean).length : 0;

  return (
    <div>
      <PageHeader title="New analysis" subtitle="Upload your CV and tell us the job you’re aiming for." />
      <Stepper step={step} />

      {!APP_CONFIG.isApiConfigured && (
        <Alert variant="info" title="Backend not connected" className="mb-5"
          action={APP_CONFIG.enableDevDemo && (
            <button type="button" onClick={handleDemo} className="inline-flex items-center gap-1.5 rounded-lg bg-surface px-3 py-1.5 text-xs font-semibold text-brand-600">
              <FlaskConical className="h-3.5 w-3.5" aria-hidden="true" /> Preview demo report
            </button>
          )}>
          Set VITE_API_BASE_URL to connect to the live API.
        </Alert>
      )}
      {error && <Alert variant="error" className="mb-5">{error}</Alert>}

      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        <div className="space-y-6">
          {/* 1 · CV */}
          <Card className="p-6">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-bold">1 · Your CV</h2>
                <p className="text-xs text-slate-400">PDF or DOCX, up to {APP_CONFIG.maxCvSizeMb} MB</p>
              </div>
              {cvRef && (
                <span className="inline-flex items-center gap-1 rounded-full bg-[#CCFBF1] px-3 py-1 text-xs font-semibold text-[#0F766E]">
                  <Check className="h-3.5 w-3.5" aria-hidden="true" /> Parsed
                </span>
              )}
            </div>

            <input
              ref={fileInput}
              type="file"
              accept=".pdf,.docx"
              className="sr-only"
              aria-label="Choose your CV file"
              onChange={(e) => e.target.files?.[0] && handleFile(e.target.files[0])}
            />

            {cvFile ? (
              <div className="mt-5 flex items-center gap-4 rounded-2xl bg-slate-50 p-4">
                <IconTile icon={FileText} tone="rose" size={44} />
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold">{cvFile.name}</p>
                  <p className="text-xs text-slate-400">
                    {Math.max(1, Math.round(cvFile.size / 1024))} KB ·{' '}
                    {uploading ? 'uploading and reading…' : cvRef ? 'uploaded securely just now' : 'ready'}
                  </p>
                </div>
                {uploading ? (
                  <Loader2 className="h-5 w-5 animate-spin text-brand-600" aria-label="Uploading" />
                ) : (
                  <button type="button" onClick={() => fileInput.current?.click()} className="text-sm font-semibold text-brand-600 hover:text-brand-700">
                    Replace
                  </button>
                )}
              </div>
            ) : (
              <button
                type="button"
                onClick={() => fileInput.current?.click()}
                onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
                onDragLeave={() => setDragOver(false)}
                onDrop={(e) => { e.preventDefault(); setDragOver(false); e.dataTransfer.files?.[0] && handleFile(e.dataTransfer.files[0]); }}
                className={`mt-5 flex w-full flex-col items-center gap-3 rounded-2xl border-2 border-dashed p-10 text-center transition ${
                  dragOver ? 'border-brand-600 bg-brand-50' : 'border-slate-300 bg-slate-50 hover:border-brand-400'
                }`}
              >
                <IconTile icon={UploadCloud} tone="brand" size={48} />
                <span className="text-sm font-semibold">Drag &amp; drop your CV, or <span className="text-brand-600">browse files</span></span>
                <span className="text-xs text-slate-400">Text-based PDF or DOCX works best</span>
              </button>
            )}

            {cvRef && (
              <>
                <p className="mt-6 text-[11px] font-bold tracking-widest text-slate-400 uppercase">We read</p>
                <div className="mt-2 grid gap-3 sm:grid-cols-3">
                  {[
                    ['Words', words.toLocaleString()],
                    ['Read with', cvRef.extractionMethod === 'textract_ocr' ? 'OCR (scanned)' : cvRef.extractionMethod || 'Text'],
                    ['Stored', 'Private S3'],
                  ].map(([k, v]) => (
                    <div key={k} className="rounded-xl border border-slate-200 p-3.5">
                      <p className="text-xs text-slate-400">{k}</p>
                      <p className="mt-0.5 font-semibold">{v}</p>
                    </div>
                  ))}
                </div>
              </>
            )}
          </Card>

          {/* 2 · Job */}
          <Card className="p-6">
            <h2 className="text-lg font-bold">2 · The job you want</h2>
            <p className="text-xs text-slate-400">We use this to compute your match score and salary range.</p>
            <div className="mt-5 grid gap-4 sm:grid-cols-3">
              <Select id="job-title" label="Job title" icon={Briefcase} value={jobTitle} onChange={(e) => setJobTitle(e.target.value)}>
                <option value="">Detect from CV / JD</option>
                {MODEL_JOB_TITLES.map((t) => <option key={t} value={t}>{t}</option>)}
              </Select>
              <Select id="level" label="Experience level" icon={Gauge} value={level} onChange={(e) => setLevel(e.target.value)}>
                <option value="">From my CV</option>
                {LEVELS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </Select>
              <Select id="city" label="City" icon={MapPin} value={city} onChange={(e) => setCity(e.target.value)}>
                {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </Select>
              <Select id="work" label="Work setting" icon={Laptop} value={workArrangement} onChange={(e) => setWorkArrangement(e.target.value)}>
                <option value="">Not specified</option>
                {['On-site', 'Hybrid', 'Remote'].map((c) => <option key={c} value={c}>{c}</option>)}
              </Select>
              <Select id="size" label="Company size" icon={Building2} value={companySize} onChange={(e) => setCompanySize(e.target.value)}>
                <option value="">Not specified</option>
                {['Startup', 'Mid-size', 'Enterprise'].map((c) => <option key={c} value={c}>{c}</option>)}
              </Select>
            </div>
            <label htmlFor="jd" className="mt-5 mb-1.5 block text-sm font-semibold">Job description</label>
            <div className="rounded-2xl border border-slate-300 bg-surface p-1 focus-within:border-brand-600 focus-within:ring-2 focus-within:ring-brand-600/20">
              <textarea
                id="jd"
                rows={8}
                maxLength={MAX_JD}
                value={jobDescription}
                onChange={(e) => setJobDescription(e.target.value)}
                placeholder="Paste the full job description: responsibilities, required skills, tools and years of experience…"
                className="w-full resize-y rounded-xl bg-transparent p-3 text-sm leading-relaxed text-ink placeholder:text-slate-400 focus:outline-none"
              />
              <p className="px-3 pb-2 text-right text-xs text-slate-400">{jobDescription.length.toLocaleString()} / {MAX_JD.toLocaleString()} characters</p>
            </div>
          </Card>
        </div>

        {/* What you'll get */}
        <Card className="flex h-fit flex-col p-6 lg:sticky lg:top-6">
          <h2 className="text-lg font-bold">What you’ll get</h2>
          <ul className="mt-5 space-y-4">
            {WHAT_YOU_GET.map((w) => (
              <li key={w.title} className="flex items-center gap-3">
                <IconTile icon={w.icon} tone={w.tone} size={38} />
                <div>
                  <p className="text-sm font-semibold">{w.title}</p>
                  <p className="text-xs text-slate-400">{w.text}</p>
                </div>
              </li>
            ))}
          </ul>
          <div className="mt-8 flex items-start gap-2.5 rounded-xl bg-slate-100 p-3.5 text-xs text-slate-500">
            <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            Your CV is encrypted and stored privately. You can delete it anytime.
          </div>
          <button
            type="button"
            onClick={handleAnalyze}
            disabled={!canAnalyze}
            className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-brand-600 py-3.5 text-sm font-semibold text-white shadow-[0_10px_24px_-10px_rgba(79,70,229,0.8)] transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Analyze my CV <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </button>
          <p className="mt-2 text-center text-xs text-slate-400">
            {!cvRef ? 'Upload your CV first' : !jdCheck.valid ? `Add the job description (${APP_CONFIG.minJobDescriptionLength}+ characters)` : 'Ready when you are'}
          </p>
        </Card>
      </div>
    </div>
  );
}
