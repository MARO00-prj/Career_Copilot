import { Loader2 } from 'lucide-react';

const VARIANT_CLASSES = {
  primary:
    'bg-brand-600 text-white hover:bg-brand-700 border border-transparent shadow-[0_8px_20px_-8px_rgba(79,70,229,0.65)]',
  navy:
    'bg-night text-white hover:bg-night-2 border border-transparent shadow-xs',
  secondary:
    'bg-surface text-ink border border-slate-300 hover:bg-slate-50 hover:border-slate-400 shadow-xs',
  ghost:
    'bg-transparent text-brand-600 border border-transparent hover:bg-brand-50',
  danger:
    'bg-rose-600 text-white hover:bg-rose-700 border border-transparent shadow-[0_8px_20px_-8px_rgba(225,29,72,0.6)]',
};

const SIZE_CLASSES = {
  sm: 'px-3.5 py-2 text-xs rounded-xl gap-1.5',
  md: 'px-5 py-2.5 text-sm rounded-xl gap-2',
  lg: 'px-6 py-3.5 text-[15px] rounded-2xl gap-2',
};

export function Button({
  children,
  type = 'button',
  variant = 'primary',
  size = 'md',
  loading = false,
  disabled = false,
  className = '',
  ...props
}) {
  const isDisabled = disabled || loading;
  return (
    <button
      type={type}
      disabled={isDisabled}
      aria-busy={loading || undefined}
      className={`inline-flex items-center justify-center font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-55 ${
        VARIANT_CLASSES[variant] || VARIANT_CLASSES.primary
      } ${SIZE_CLASSES[size] || SIZE_CLASSES.md} ${className}`}
      {...props}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin shrink-0" aria-hidden="true" />}
      {children}
    </button>
  );
}
