/** Small building blocks that repeat across the Figma screens. */

const TILE = {
  brand: 'bg-brand-50 text-brand-600',
  teal: 'bg-[#CCFBF1] text-[#0D9488]',
  amber: 'bg-[#FEF3C7] text-[#D97706]',
  rose: 'bg-[#FFE4E6] text-[#E11D48]',
  violet: 'bg-[#F3E8FF] text-[#9333EA]',
  slate: 'bg-slate-100 text-slate-500',
};

export function IconTile({ icon: Icon, tone = 'brand', size = 40, className = '' }) {
  return (
    <span
      className={`inline-flex shrink-0 items-center justify-center rounded-xl ${TILE[tone] || TILE.brand} ${className}`}
      style={{ width: size, height: size }}
    >
      <Icon style={{ width: size * 0.45, height: size * 0.45 }} aria-hidden="true" />
    </span>
  );
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="text-3xl font-extrabold tracking-tight text-ink sm:text-[40px] sm:leading-[1.1]">{title}</h1>
        {subtitle && <p className="mt-1.5 text-[15px] text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-3">{actions}</div>}
    </div>
  );
}

const CHIP = {
  matched: 'bg-[#CCFBF1] text-[#0F766E]',
  partial: 'bg-[#FEF3C7] text-[#B45309]',
  missing: 'bg-[#FFE4E6] text-[#BE123C]',
  brand: 'bg-brand-50 text-brand-600',
  neutral: 'bg-slate-100 text-slate-600',
};

export function Chip({ children, tone = 'neutral', icon: Icon, className = '' }) {
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-medium ${CHIP[tone] || CHIP.neutral} ${className}`}>
      {Icon && <Icon className="h-3.5 w-3.5" aria-hidden="true" />}
      {children}
    </span>
  );
}

/** Segmented tabs like the Copilot header (Cover letter · Interview prep · Skill plan). */
export function SegTabs({ tabs, value, onChange }) {
  return (
    <div role="tablist" className="inline-flex rounded-2xl bg-slate-100 p-1">
      {tabs.map(({ id, label, icon: Icon }) => {
        const on = value === id;
        return (
          <button
            key={id}
            role="tab"
            id={`tab-${id}`}
            aria-selected={on}
            aria-controls={`panel-${id}`}
            type="button"
            onClick={() => onChange(id)}
            className={`inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-medium transition ${
              on ? 'bg-surface font-semibold text-ink shadow-[0_2px_8px_rgba(15,23,42,0.08)]' : 'text-slate-500 hover:text-ink'
            }`}
          >
            {Icon && <Icon className="h-4 w-4" aria-hidden="true" />}
            {label}
          </button>
        );
      })}
    </div>
  );
}

/** Horizontal progress bar (match bars, plan progress). */
export function Bar({ value, color = '#4F46E5', className = '' }) {
  const v = Math.max(0, Math.min(100, Number(value) || 0));
  return (
    <div className={`h-2 w-full overflow-hidden rounded-full bg-slate-100 ${className}`}>
      <div className="h-full rounded-full" style={{ width: `${v}%`, background: color }} />
    </div>
  );
}

export function matchColor(score) {
  if (score >= 75) return '#0D9488';
  if (score >= 50) return '#4F46E5';
  return '#D97706';
}

export function matchLabel(score) {
  if (score >= 75) return 'Strong match';
  if (score >= 50) return 'Good match';
  if (score >= 30) return 'Partial match';
  return 'Low match';
}
