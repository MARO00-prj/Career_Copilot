const TONE_CLASSES = {
  neutral: 'bg-slate-100 text-slate-700 border-slate-200',
  teal: 'bg-brand-50 text-brand-700 border-brand-100',
  navy: 'bg-slate-100 text-ink border-slate-200',
  success: 'bg-[#CCFBF1] text-[#0F766E] border-[#99F6E4]',
  warning: 'bg-[#FEF3C7] text-[#B45309] border-[#FDE68A]',
  danger: 'bg-[#FFE4E6] text-[#BE123C] border-[#FECDD3]',
};

export function Badge({ children, tone = 'neutral', className = '' }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-3 py-1 text-xs font-semibold ${
        TONE_CLASSES[tone] || TONE_CLASSES.neutral
      } ${className}`}
    >
      {children}
    </span>
  );
}
