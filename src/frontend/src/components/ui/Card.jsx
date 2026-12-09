export function Card({ children, className = '' }) {
  return (
    <div
      className={`rounded-[20px] border border-slate-200 bg-surface shadow-[0_1px_2px_rgba(15,23,42,0.04),0_12px_32px_-16px_rgba(15,23,42,0.10)] ${className}`}
    >
      {children}
    </div>
  );
}

export function CardHeader({ children, className = '' }) {
  return <div className={`px-6 pt-6 pb-2 ${className}`}>{children}</div>;
}

export function CardTitle({ children, className = '' }) {
  return (
    <h2 className={`text-lg font-bold tracking-tight text-ink ${className}`}>
      {children}
    </h2>
  );
}

export function CardDescription({ children, className = '' }) {
  return <p className={`mt-1 text-sm text-slate-500 ${className}`}>{children}</p>;
}

export function CardBody({ children, className = '' }) {
  return <div className={`p-6 ${className}`}>{children}</div>;
}
