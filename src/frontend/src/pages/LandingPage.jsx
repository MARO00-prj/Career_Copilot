import { ArrowRight, Upload, Target, BarChart3, Coins, TrendingUp, Sparkles, Check, X, TriangleAlert } from 'lucide-react';
import { Link } from '../lib/router.jsx';
import { useAppState } from '../context/AppStateContext.jsx';
import { IconTile } from '../components/ui/Kit.jsx';

const STEPS = [
  { n: '01', icon: Upload, title: 'Upload your CV', text: 'PDF or DOCX. We extract your skills, experience and education automatically.' },
  { n: '02', icon: Target, title: 'Add the job you want', text: 'Paste a job description or pick a role — we compare it to your profile.' },
  { n: '03', icon: BarChart3, title: 'Get your report', text: 'Salary range in EGP, match score, skill gaps and AI-written application help.' },
];

const FEATURES = [
  { icon: Coins, tone: 'amber', title: 'Salary range in EGP', text: 'Trained on the EgyTech 2024 survey of Egyptian tech professionals.' },
  { icon: Target, tone: 'brand', title: 'Job match score', text: 'See a 0–100% fit between your CV and the job description.' },
  { icon: TrendingUp, tone: 'teal', title: 'Skill gap plan', text: 'Know exactly which skills to learn next, with a weekly plan.' },
  { icon: Sparkles, tone: 'violet', title: 'AI application help', text: 'Cover letter and likely interview questions, written by Amazon Bedrock.' },
];

const FAQ = [
  ['Is my CV safe?', 'Your CV is stored in a private Amazon S3 bucket, only you can open your reports, and you can delete everything from Settings at any time.'],
  ['Where do the salary numbers come from?', 'From a model trained on 2,100+ answers to the EgyTech 2024 salary survey. We show a range, not one number, because real offers vary.'],
  ['Which jobs are covered?', 'The salary model knows 19 tech job titles, from Data Analytics to Engineering Manager. Other roles fall back to a general estimate.'],
  ['Does the AI invent things?', 'The copilot writes only from your CV and the job, uses our curated guides, and Bedrock Guardrails block unsafe or personal content. Always review before sending.'],
];

function Logo({ light = false }) {
  return (
    <span className="flex items-center gap-3">
      <img src="/logo.png" alt="" className="h-10 w-10 rounded-full" />
      <span className={`text-lg font-bold tracking-tight ${light ? 'text-white' : 'text-ink'}`}>Career Copilot</span>
    </span>
  );
}

export function LandingPage() {
  const { user } = useAppState();
  const startTo = user ? '/analyze' : '/register';

  return (
    <div className="min-h-screen bg-slate-50 text-ink">
      {/* Hero */}
      <section className="relative overflow-hidden bg-[linear-gradient(135deg,#0B1026_0%,#1E1B4B_60%,#312E81_100%)] text-white">
        <div className="pointer-events-none absolute -top-40 right-0 h-[480px] w-[480px] rounded-full bg-brand-600/30 blur-3xl" aria-hidden="true" />
        <header className="relative mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
          <Logo light />
          <nav className="hidden items-center gap-8 text-sm text-slate-300 md:flex" aria-label="Sections">
            <a href="#how" className="hover:text-white">How it works</a>
            <a href="#features" className="hover:text-white">Features</a>
            <a href="#insights" className="hover:text-white">Salary insights</a>
            <a href="#faq" className="hover:text-white">FAQ</a>
          </nav>
          <div className="flex items-center gap-3">
            {!user && <Link to="/login" className="text-sm font-semibold text-white hover:text-brand-200">Sign in</Link>}
            <Link to={startTo} className="rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-[0_8px_20px_-8px_rgba(79,70,229,0.8)] hover:bg-brand-500">
              {user ? 'Open app' : 'Get started'}
            </Link>
          </div>
        </header>

        <div className="relative mx-auto grid max-w-6xl items-center gap-12 px-6 pt-8 pb-20 lg:grid-cols-[1.1fr_1fr]">
          <div className="cc-rise">
            <span className="inline-flex items-center gap-2 rounded-full border border-brand-400/40 bg-white/5 px-3.5 py-1.5 text-xs text-slate-200">
              <Sparkles className="h-3.5 w-3.5 text-brand-300" aria-hidden="true" /> Built for Egypt’s tech market · Powered by AWS
            </span>
            <h1 className="mt-6 text-5xl leading-[1.05] font-extrabold tracking-tight sm:text-6xl">
              Know your worth.
              <br />
              Land the right role.
            </h1>
            <p className="mt-6 max-w-xl text-base leading-relaxed text-slate-300 sm:text-lg">
              Upload your CV and a job description. Career Copilot shows your expected salary in EGP, how well you match the job,
              the skills you’re missing — and writes your cover letter and interview prep.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to={startTo} className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-3 text-sm font-semibold text-white shadow-[0_10px_24px_-10px_rgba(79,70,229,0.9)] hover:bg-brand-500">
                Analyze my CV — free <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
              <a href="#how" className="inline-flex items-center rounded-xl bg-white px-5 py-3 text-sm font-semibold text-ink hover:bg-slate-100">
                See how it works
              </a>
            </div>
            <dl className="mt-10 flex flex-wrap gap-10">
              {[['2,100+', 'Egyptian salaries analysed'], ['19', 'tech job titles covered'], ['4', 'AI models behind each report']].map(([v, l]) => (
                <div key={l}>
                  <dt className="sr-only">{l}</dt>
                  <dd className="text-2xl font-bold">{v}</dd>
                  <dd className="text-xs text-slate-400">{l}</dd>
                </div>
              ))}
            </dl>
          </div>

          {/* Sample report card */}
          <div className="cc-rise rounded-[24px] bg-white p-7 text-ink shadow-[0_40px_80px_-30px_rgba(0,0,0,0.6)] [animation-delay:150ms]" aria-label="Sample report">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="font-bold">Machine Learning Engineer</p>
                <p className="text-xs text-slate-400">Sample report · Cairo · Mid-level · 3 yrs</p>
              </div>
              <span className="rounded-full bg-[#CCFBF1] px-3 py-1 text-xs font-semibold text-[#0F766E]">Strong match</span>
            </div>
            <div className="mt-5 flex items-center gap-5">
              <div className="relative h-28 w-28 shrink-0">
                <svg viewBox="0 0 100 100" className="h-28 w-28 -rotate-90" aria-hidden="true">
                  <circle cx="50" cy="50" r="42" fill="none" stroke="#EEF2FF" strokeWidth="10" />
                  <circle cx="50" cy="50" r="42" fill="none" stroke="#4F46E5" strokeWidth="10" strokeLinecap="round" strokeDasharray={2 * Math.PI * 42} strokeDashoffset={2 * Math.PI * 42 * 0.22} />
                </svg>
                <div className="absolute inset-0 flex flex-col items-center justify-center">
                  <span className="text-2xl font-extrabold">78%</span>
                  <span className="text-[11px] text-slate-400">match</span>
                </div>
              </div>
              <div className="flex-1 rounded-2xl bg-slate-50 p-4">
                <p className="text-[10px] font-bold tracking-widest text-slate-400 uppercase">Expected salary / month</p>
                <p className="mt-1 text-2xl font-extrabold">EGP 31,000</p>
                <p className="text-xs text-slate-500">Range EGP 23,900 – 40,300</p>
                <div className="mt-2 h-1.5 rounded-full bg-brand-100"><div className="h-full w-1/2 rounded-full bg-brand-600" /></div>
              </div>
            </div>
            <p className="mt-5 text-sm text-slate-500">Skills vs. job description</p>
            <div className="mt-2 flex flex-wrap gap-2 text-xs font-medium">
              {['Python', 'scikit-learn', 'SQL'].map((s) => (
                <span key={s} className="inline-flex items-center gap-1 rounded-full bg-[#CCFBF1] px-2.5 py-1 text-[#0F766E]"><Check className="h-3 w-3" />{s}</span>
              ))}
              <span className="inline-flex items-center gap-1 rounded-full bg-[#FEF3C7] px-2.5 py-1 text-[#B45309]"><TriangleAlert className="h-3 w-3" />Docker</span>
              {['AWS SageMaker', 'MLOps'].map((s) => (
                <span key={s} className="inline-flex items-center gap-1 rounded-full bg-[#FFE4E6] px-2.5 py-1 text-[#BE123C]"><X className="h-3 w-3" />{s}</span>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* How it works */}
      <section id="how" className="mx-auto max-w-6xl px-6 py-20">
        <p className="text-center text-xs font-bold tracking-widest text-brand-600 uppercase">How it works</p>
        <h2 className="mt-3 text-center text-3xl font-extrabold tracking-tight sm:text-4xl">From CV to job-ready in three steps</h2>
        <div className="mt-10 grid gap-5 md:grid-cols-3">
          {STEPS.map((s) => (
            <div key={s.n} className="rounded-[20px] border border-slate-200 bg-surface p-7 shadow-[0_12px_32px_-18px_rgba(15,23,42,0.18)]">
              <div className="flex items-center justify-between">
                <IconTile icon={s.icon} tone="brand" size={44} />
                <span className="text-2xl font-bold text-slate-300">{s.n}</span>
              </div>
              <h3 className="mt-8 text-lg font-bold">{s.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-500">{s.text}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Features */}
      <section id="features" className="mx-auto max-w-6xl px-6 pb-20">
        <p className="text-xs font-bold tracking-widest text-brand-600 uppercase">What you get</p>
        <h2 className="mt-3 text-3xl font-extrabold tracking-tight sm:text-4xl">Everything you need before you apply</h2>
        <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map((f) => (
            <div key={f.title} className="rounded-[20px] border border-slate-200 bg-surface p-6">
              <IconTile icon={f.icon} tone={f.tone} size={44} />
              <h3 className="mt-5 font-bold">{f.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-500">{f.text}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Salary insights (real medians from the EgyTech data) */}
      <section id="insights" className="mx-auto max-w-6xl px-6 pb-20">
        <div className="grid gap-6 rounded-[24px] border border-slate-200 bg-surface p-8 lg:grid-cols-[1fr_1.3fr] lg:items-center">
          <div>
            <p className="text-xs font-bold tracking-widest text-brand-600 uppercase">Salary insights</p>
            <h2 className="mt-3 text-2xl font-extrabold tracking-tight sm:text-3xl">Experience pays in Egypt’s tech market</h2>
            <p className="mt-3 text-sm leading-relaxed text-slate-500">
              Median monthly pay in Egypt’s tech sector by years of experience, from 2,107 EgyTech 2024 survey answers.
            </p>
          </div>
          <div className="flex h-56 items-end gap-3" role="img" aria-label="Median monthly salary: 0–1 years EGP 15,000; 1–3 years 25,500; 3–5 years 43,000; 5–8 years 62,000; 8+ years 77,000">
            {[['0–1 yrs', 15000], ['1–3 yrs', 25500], ['3–5 yrs', 43000], ['5–8 yrs', 62000], ['8+ yrs', 77000]].map(([l, v]) => (
              <div key={l} className="flex flex-1 flex-col items-center gap-2">
                <span className="text-xs font-semibold text-slate-500">{Math.round(v / 1000)}k</span>
                <div className="w-full rounded-t-lg bg-brand-600" style={{ height: `${(v / 77000) * 160}px` }} />
                <span className="text-xs text-slate-400">{l}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* FAQ */}
      <section id="faq" className="mx-auto max-w-3xl px-6 pb-20">
        <h2 className="text-center text-3xl font-extrabold tracking-tight">Questions, answered</h2>
        <div className="mt-8 space-y-3">
          {FAQ.map(([q, a]) => (
            <details key={q} className="group rounded-2xl border border-slate-200 bg-surface p-5">
              <summary className="cursor-pointer list-none font-semibold">{q}</summary>
              <p className="mt-2 text-sm leading-relaxed text-slate-500">{a}</p>
            </details>
          ))}
        </div>
      </section>

      {/* CTA */}
      <section className="mx-auto max-w-6xl px-6 pb-16">
        <div className="flex flex-wrap items-center justify-between gap-6 rounded-[24px] bg-[linear-gradient(100deg,#4F46E5,#7C3AED)] px-10 py-12 text-white">
          <div>
            <h2 className="text-3xl font-extrabold tracking-tight">Ready to see what you’re worth?</h2>
            <p className="mt-2 text-sm text-brand-100">Free during the DEPI pilot. Your CV stays private.</p>
          </div>
          <Link to={startTo} className="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-semibold text-ink hover:bg-slate-100">
            Start your analysis <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </section>

      <footer className="border-t border-slate-200 px-6 py-6 text-xs text-slate-400">
        <div className="mx-auto flex max-w-6xl flex-wrap justify-between gap-2">
          <span>© 2026 Career Copilot · DEPI AWS Machine Learning graduation project</span>
          <span>Estimates are informational, not guarantees.</span>
        </div>
      </footer>
    </div>
  );
}
