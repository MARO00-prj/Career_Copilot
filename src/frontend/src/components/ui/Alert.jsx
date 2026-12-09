import { AlertCircle, CheckCircle2, Info, AlertTriangle } from 'lucide-react';

const ALERT_STYLES = {
  info: {
    container: 'border-sky-200 bg-sky-50/80 text-sky-950',
    icon: Info,
    iconColor: 'text-sky-700',
  },
  success: {
    container: 'border-emerald-200 bg-emerald-50/80 text-emerald-950',
    icon: CheckCircle2,
    iconColor: 'text-emerald-700',
  },
  warning: {
    container: 'border-amber-200 bg-amber-50/90 text-amber-950',
    icon: AlertTriangle,
    iconColor: 'text-amber-700',
  },
  error: {
    container: 'border-red-200 bg-red-50/90 text-red-950',
    icon: AlertCircle,
    iconColor: 'text-red-700',
  },
};

export function Alert({
  variant = 'info',
  title,
  children,
  action,
  className = '',
}) {
  const style = ALERT_STYLES[variant] || ALERT_STYLES.info;
  const Icon = style.icon;
  const role = variant === 'error' ? 'alert' : 'status';

  return (
    <div
      role={role}
      className={`flex items-start justify-between gap-3 rounded-xl border px-4 py-3 text-sm ${style.container} ${className}`}
    >
      <div className="flex items-start gap-2.5">
        <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${style.iconColor}`} aria-hidden="true" />
        <div className="space-y-0.5">
          {title && <p className="font-semibold">{title}</p>}
          <div className="text-xs leading-relaxed opacity-90 sm:text-sm">{children}</div>
        </div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}
