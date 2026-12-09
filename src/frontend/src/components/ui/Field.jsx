import { useId } from 'react';

function FieldWrapper({ id, label, required, hint, error, rightHeader, children }) {
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;

  return (
    <div>
      {(label || rightHeader) && (
        <div className="mb-1.5 flex items-center justify-between gap-2">
          {label && (
            <label htmlFor={id} className="block text-sm font-semibold text-ink">
              {label}
              {required && (
                <span className="ml-0.5 text-red-600" aria-hidden="true">
                  *
                </span>
              )}
            </label>
          )}
          {rightHeader}
        </div>
      )}
      {children({ hintId, errorId })}
      {hint && !error && (
        <p id={hintId} className="mt-1.5 text-xs text-slate-500">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} role="alert" className="mt-1.5 text-xs font-medium text-red-700">
          {error}
        </p>
      )}
    </div>
  );
}

export function InputField({
  id: providedId,
  label,
  required = false,
  hint,
  error,
  leftIcon: LeftIcon,
  rightAdornment,
  className = '',
  ...props
}) {
  const autoId = useId();
  const id = providedId || autoId;

  return (
    <FieldWrapper id={id} label={label} required={required} hint={hint} error={error}>
      {({ hintId, errorId }) => (
        <div className="relative">
          {LeftIcon && (
            <LeftIcon
              className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
          )}
          <input
            id={id}
            required={required}
            aria-invalid={Boolean(error) || undefined}
            aria-describedby={[hintId, errorId].filter(Boolean).join(' ') || undefined}
            className={`w-full rounded-xl border bg-surface py-3 text-sm text-ink placeholder:text-slate-400 transition focus:outline-none focus:ring-2 ${
              LeftIcon ? 'pl-10' : 'pl-3.5'
            } ${rightAdornment ? 'pr-10' : 'pr-3.5'} ${
              error
                ? 'border-red-400 focus:border-red-500 focus:ring-red-500/20'
                : 'border-slate-300 focus:border-[#4F46E5] focus:ring-[#4F46E5]/20'
            } ${className}`}
            {...props}
          />
          {rightAdornment && (
            <div className="absolute top-1/2 right-3 -translate-y-1/2">{rightAdornment}</div>
          )}
        </div>
      )}
    </FieldWrapper>
  );
}

export function TextAreaField({
  id: providedId,
  label,
  required = false,
  hint,
  error,
  rightHeader,
  className = '',
  ...props
}) {
  const autoId = useId();
  const id = providedId || autoId;

  return (
    <FieldWrapper
      id={id}
      label={label}
      required={required}
      hint={hint}
      error={error}
      rightHeader={rightHeader}
    >
      {({ hintId, errorId }) => (
        <textarea
          id={id}
          required={required}
          aria-invalid={Boolean(error) || undefined}
          aria-describedby={[hintId, errorId].filter(Boolean).join(' ') || undefined}
          className={`w-full resize-y rounded-xl border bg-surface p-3.5 text-sm leading-relaxed text-slate-900 placeholder:text-slate-400 transition focus:outline-none focus:ring-2 ${
            error
              ? 'border-red-400 focus:border-red-500 focus:ring-red-500/20'
              : 'border-slate-300 focus:border-[#4F46E5] focus:ring-[#4F46E5]/20'
          } ${className}`}
          {...props}
        />
      )}
    </FieldWrapper>
  );
}

export function SelectField({
  id: providedId,
  label,
  required = false,
  hint,
  error,
  children,
  className = '',
  ...props
}) {
  const autoId = useId();
  const id = providedId || autoId;

  return (
    <FieldWrapper id={id} label={label} required={required} hint={hint} error={error}>
      {({ hintId, errorId }) => (
        <select
          id={id}
          required={required}
          aria-invalid={Boolean(error) || undefined}
          aria-describedby={[hintId, errorId].filter(Boolean).join(' ') || undefined}
          className={`w-full rounded-xl border bg-surface px-3 py-2.5 text-sm text-slate-900 transition focus:outline-none focus:ring-2 ${
            error
              ? 'border-red-400 focus:border-red-500 focus:ring-red-500/20'
              : 'border-slate-300 focus:border-[#4F46E5] focus:ring-[#4F46E5]/20'
          } ${className}`}
          {...props}
        >
          {children}
        </select>
      )}
    </FieldWrapper>
  );
}
