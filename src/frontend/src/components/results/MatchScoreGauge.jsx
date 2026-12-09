// Same thresholds and labels as the backend match engine
function getAlignmentDescriptor(score) {
  if (score >= 75) return { label: 'Strong match', stroke: '#4F46E5', badgeTone: 'success' };
  if (score >= 50) return { label: 'Good match', stroke: '#6366F1', badgeTone: 'teal' };
  if (score >= 30) return { label: 'Partial match', stroke: '#D97706', badgeTone: 'warning' };
  return { label: 'Low match', stroke: '#E11D48', badgeTone: 'danger' };
}

export function MatchScoreGauge({ score, wasClamped = false }) {
  if (score === null || score === undefined) {
    return (
      <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-4 text-sm text-slate-600">
        Match score was not returned for this analysis.
      </div>
    );
  }

  const descriptor = getAlignmentDescriptor(score);
  const radius = 44;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (score / 100) * circumference;

  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
      <div className="relative flex h-28 w-28 shrink-0 items-center justify-center">
        <svg
          className="h-28 w-28 -rotate-90"
          viewBox="0 0 100 100"
          role="img"
          aria-label={`Estimated skill match score: ${score} percent (${descriptor.label})`}
        >
          <circle
            cx="50"
            cy="50"
            r={radius}
            fill="none"
            stroke="#EEF2FF"
            strokeWidth="10"
          />
          <circle
            cx="50"
            cy="50"
            r={radius}
            fill="none"
            stroke={descriptor.stroke}
            strokeWidth="10"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="text-2xl font-bold text-ink">{score}%</span>
          <span className="text-[11px] font-medium text-slate-500">Match</span>
        </div>
      </div>

      <div className="space-y-1.5">
        <p className="text-base font-semibold text-ink">{descriptor.label}</p>
        <p className="text-xs leading-relaxed text-slate-600">
          Estimated from CV and job description skill alignment. This score is an informational
          guide and does not represent a hiring probability.
        </p>
        {wasClamped && (
          <p className="text-xs text-amber-700">
            Note: Returned score was outside 0–100 and normalized for display.
          </p>
        )}
      </div>
    </div>
  );
}
