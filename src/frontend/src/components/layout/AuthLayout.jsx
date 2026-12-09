import { Coins, Target, TrendingUp, Mail, ShieldCheck } from 'lucide-react';

const POINTS = [
  { icon: Coins, text: 'Realistic salary ranges in EGP' },
  { icon: Target, text: 'Match score for any job description' },
  { icon: TrendingUp, text: 'A clear plan to close your skill gaps' },
  { icon: Mail, text: 'Cover letters & interview prep in seconds' },
];

/** Split layout used by Sign in and Create account, as in the Figma "Sign up" screen. */
export function AuthLayout({ children }) {
  return (
    <div className="flex min-h-screen bg-surface text-ink">
      <aside className="relative hidden w-[44%] max-w-[620px] flex-col justify-between overflow-hidden bg-night p-12 text-white lg:flex">
        <div
          className="pointer-events-none absolute -top-40 -right-40 h-[520px] w-[520px] rounded-full bg-brand-600/25 blur-3xl"
          aria-hidden="true"
        />
        <div className="relative flex items-center gap-3">
          <img src="/logo.png" alt="" className="h-11 w-11 rounded-full" />
          <span className="text-lg font-bold tracking-tight">Career Copilot</span>
        </div>

        <div className="relative space-y-8">
          <h1 className="text-4xl leading-tight font-extrabold tracking-tight xl:text-[44px]">
            Your AI copilot for Egypt’s tech job market.
          </h1>
          <ul className="space-y-4">
            {POINTS.map(({ icon: Icon, text }) => (
              <li key={text} className="flex items-center gap-3 text-[15px] text-slate-200">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white/10">
                  <Icon className="h-4 w-4 text-brand-300" aria-hidden="true" />
                </span>
                {text}
              </li>
            ))}
          </ul>
        </div>

        <p className="relative flex items-center gap-2 text-xs text-slate-400">
          <ShieldCheck className="h-4 w-4" aria-hidden="true" />
          Built on AWS · Bedrock · SageMaker · Cognito
        </p>
      </aside>

      <main id="main-content" className="flex flex-1 items-center justify-center px-5 py-10 sm:px-10">
        <div className="w-full max-w-md">
          <div className="mb-8 flex items-center gap-3 lg:hidden">
            <img src="/logo.png" alt="" className="h-10 w-10 rounded-full" />
            <span className="text-lg font-bold tracking-tight">Career Copilot</span>
          </div>
          {children}
        </div>
      </main>
    </div>
  );
}
