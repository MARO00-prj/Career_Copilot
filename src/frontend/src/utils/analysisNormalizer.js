import { APP_CONFIG } from '../config/env.js';

/**
 * Safely converts a value to a finite number, or null.
 * @param {unknown} val
 * @returns {number | null}
 */
function toFiniteNumber(val) {
  if (val === null || val === undefined || val === '') return null;
  const num = Number(val);
  return Number.isFinite(num) ? num : null;
}

/**
 * Safely converts an unknown array of strings.
 * @param {unknown} list
 * @returns {string[]}
 */
function toStringArray(list) {
  if (!Array.isArray(list)) return [];
  return list
    .map((item) => (typeof item === 'string' ? item.trim() : ''))
    .filter(Boolean);
}

/**
 * Normalizes a salary sub-object from either nested `salary` or flat `salary_min/max/avg` shapes.
 * @param {Record<string, any>} raw
 * @param {string[]} warnings
 * @returns {import('../types/contracts.js').SalaryEstimate | null}
 */
function normalizeSalary(raw, warnings) {
  const s = raw?.salary && typeof raw.salary === 'object' ? raw.salary : raw;
  const min = toFiniteNumber(s?.min ?? s?.salary_min ?? s?.salaryMin);
  const max = toFiniteNumber(s?.max ?? s?.salary_max ?? s?.salaryMax);
  const average = toFiniteNumber(
    s?.average ?? s?.avg ?? s?.salary_typical ?? s?.salary_avg ?? s?.salaryAvg
  );

  if (min === null && max === null && average === null) {
    return null;
  }

  const rawCurrency =
    (typeof s?.currency === 'string' && s.currency.trim()) ||
    (typeof raw?.currency === 'string' && raw.currency.trim()) ||
    '';

  const isCurrencyDefaulted = !rawCurrency;
  const currency = rawCurrency || APP_CONFIG.defaultCurrency;

  if (min !== null && max !== null && min > max) {
    warnings.push('Returned salary range had min greater than max; values displayed as returned.');
  }

  return {
    min,
    max,
    average,
    currency,
    isCurrencyDefaulted,
  };
}

/**
 * Normalizes skill gaps into { name, priority?, context? }.
 * @param {unknown} rawGaps
 * @returns {import('../types/contracts.js').SkillGapItem[] | null}
 */
function normalizeSkillGaps(rawGaps) {
  if (!Array.isArray(rawGaps)) return null;
  return rawGaps
    .map((item) => {
      if (typeof item === 'string') {
        const name = item.trim();
        return name ? { name } : null;
      }
      if (item && typeof item === 'object') {
        const name = String(item.name || item.skill || '').trim();
        if (!name) return null;
        return {
          name,
          priority: typeof item.priority === 'string' ? item.priority.trim() : undefined,
          context: typeof item.context === 'string' ? item.context.trim() : undefined,
        };
      }
      return null;
    })
    .filter(Boolean);
}

/**
 * Normalizes raw backend analysis payloads into a safe, predictable shape.
 * @param {unknown} rawInput
 * @param {{ isDemoData?: boolean }} [options]
 * @returns {import('../types/contracts.js').NormalizedAnalysis}
 */
/**
 * Flattens the live Career Copilot /analyze & /results shape:
 *   { analysis_id, timestamp, job:{title}, cv:{...}, match:{match_score,label,matched_skills,skill_gaps},
 *     salary:{salary_min,salary_typical,salary_max,currency,period}, copilot_input:{...} }
 * into the generic fields the rest of this normalizer understands.
 * @param {Record<string, any>} raw
 */
function adaptCareerCopilotShape(raw) {
  const match = raw.match && typeof raw.match === 'object' ? raw.match : null;
  const cv = raw.cv && typeof raw.cv === 'object' ? raw.cv : null;
  if (!match && !cv && !raw.copilot_input) return raw;

  const edu = cv?.education;
  const education =
    edu && typeof edu === 'object'
      ? [edu.details && edu.details !== edu.level ? `${edu.level} — ${edu.details}` : edu.level].filter(
          (x) => x && x !== 'Unknown'
        )
      : toStringArray(edu);

  const inputs = raw.salary && typeof raw.salary === 'object' ? raw.salary.inputs_used || {} : {};
  return {
    ...raw,
    location: raw.location ?? inputs.location,
    work_arrangement: raw.work_arrangement ?? inputs.work_setting,
    level: raw.level ?? inputs.level,
    years: raw.years ?? inputs.years ?? cv?.years_of_experience,
    model_title: inputs.title,
    jd_coverage: match?.jd_coverage_pct,
    extra_skills: match?.extra_skills,
    created_at: raw.created_at ?? raw.timestamp,
    job_title:
      raw.job_title || raw.job?.title || raw.copilot_input?.job_title || raw.salary?.inputs_used?.title || cv?.canonical_job_title || cv?.job_title || null,
    match_score: raw.match_score ?? match?.match_score,
    match_label: match?.label ?? null,
    matched_skills: raw.matched_skills ?? match?.matched_skills,
    skill_gaps: raw.skill_gaps ?? match?.skill_gaps,
    profile: raw.profile ?? (cv
      ? {
          skills: Array.isArray(cv.skills_display) ? cv.skills_display : cv.skills,
          years_of_experience: cv.years_of_experience,
          job_title: cv.canonical_job_title || cv.job_title,
          education,
          summary: raw.copilot_input?.cv_summary,
        }
      : undefined),
  };
}

export function normalizeAnalysisResult(rawInput, options = {}) {
  const raw = adaptCareerCopilotShape(rawInput && typeof rawInput === 'object' ? rawInput : {});
  const warnings = [];

  const analysisId = String(
    raw.analysisId ?? raw.analysis_id ?? raw.id ?? ''
  ).trim();

  if (!analysisId) {
    warnings.push('Analysis response did not include an analysis identifier.');
  }

  const rawScore = toFiniteNumber(raw.matchScore ?? raw.match_score);
  let matchScore = null;
  let matchScoreWasClamped = false;

  if (rawScore !== null) {
    if (rawScore < 0 || rawScore > 100) {
      matchScore = Math.max(0, Math.min(100, Math.round(rawScore)));
      matchScoreWasClamped = true;
      warnings.push('Match score was outside 0–100 and was clamped for display.');
    } else {
      matchScore = Math.round(rawScore);
    }
  }

  const rawSkillsObj = raw.skills && typeof raw.skills === 'object' && !Array.isArray(raw.skills)
    ? raw.skills
    : null;

  const matchedRaw = rawSkillsObj?.matched ?? raw.matchedSkills ?? raw.matched_skills;
  const gapsRaw = rawSkillsObj?.gaps ?? raw.skillGaps ?? raw.skill_gaps;

  const matched = Array.isArray(matchedRaw) ? toStringArray(matchedRaw) : null;
  const gaps = normalizeSkillGaps(gapsRaw);

  const rawProfile = raw.profile && typeof raw.profile === 'object' ? raw.profile : null;
  const profileSkills = toStringArray(rawProfile?.skills);
  const profileEducation = toStringArray(rawProfile?.education);
  const profileYears = toFiniteNumber(
    rawProfile?.yearsOfExperience ?? rawProfile?.years_of_experience
  );
  const profileTitle =
    typeof (rawProfile?.jobTitle ?? rawProfile?.job_title) === 'string'
      ? String(rawProfile?.jobTitle ?? rawProfile?.job_title).trim() || null
      : null;
  const profileSummary =
    typeof rawProfile?.summary === 'string'
      ? rawProfile.summary.trim() || null
      : typeof raw.cvSummary === 'string'
        ? raw.cvSummary.trim() || null
        : null;

  const hasProfile =
    Boolean(rawProfile) &&
    (profileSkills.length > 0 ||
      profileEducation.length > 0 ||
      profileYears !== null ||
      Boolean(profileTitle) ||
      Boolean(profileSummary));

  const rawQuestions = raw.interviewQuestions ?? raw.interview_questions;
  const interviewQuestions = Array.isArray(rawQuestions)
    ? rawQuestions
        .map((q) => {
          if (typeof q === 'string' && q.trim()) {
            return { question: q.trim(), rationale: null };
          }
          if (q && typeof q === 'object' && typeof q.question === 'string' && q.question.trim()) {
            return {
              question: q.question.trim(),
              rationale:
                typeof q.rationale === 'string'
                  ? q.rationale.trim() || null
                  : typeof q.guidance === 'string'
                    ? q.guidance.trim() || null
                    : null,
            };
          }
          return null;
        })
        .filter(Boolean)
    : [];

  const rawPlan = raw.developmentPlan ?? raw.development_plan ?? raw.skillDevelopmentPlan;
  const developmentPlan = Array.isArray(rawPlan)
    ? rawPlan
        .map((step) => {
          if (typeof step === 'string' && step.trim()) {
            return { title: step.trim(), description: null };
          }
          if (step && typeof step === 'object') {
            const title = String(step.title || step.skill || step.step || '').trim();
            if (!title) return null;
            return {
              title,
              description:
                typeof step.description === 'string'
                  ? step.description.trim() || null
                  : typeof step.details === 'string'
                    ? step.details.trim() || null
                    : null,
            };
          }
          return null;
        })
        .filter(Boolean)
    : [];

  const rawLetter = raw.coverLetter ?? raw.cover_letter;
  const coverLetter = typeof rawLetter === 'string' && rawLetter.trim() ? rawLetter : null;

  return {
    analysisId: analysisId || 'unsaved',
    createdAt: typeof (raw.createdAt ?? raw.created_at) === 'string'
      ? String(raw.createdAt ?? raw.created_at)
      : null,
    jobTitle:
      typeof (raw.jobTitle ?? raw.job_title) === 'string'
        ? String(raw.jobTitle ?? raw.job_title).trim() || null
        : profileTitle,
    location: typeof raw.location === 'string' ? raw.location.trim() || null : null,
    workArrangement:
      typeof (raw.workArrangement ?? raw.work_arrangement) === 'string'
        ? String(raw.workArrangement ?? raw.work_arrangement).trim() || null
        : null,
    matchScore,
    matchScoreWasClamped,
    salary: normalizeSalary(raw, warnings),
    skills: {
      matched,
      gaps,
    },
    profile: hasProfile
      ? {
          skills: profileSkills,
          yearsOfExperience: profileYears,
          jobTitle: profileTitle,
          education: profileEducation,
          summary: profileSummary,
        }
      : null,
    coverLetter,
    interviewQuestions,
    developmentPlan,
    matchLabel: typeof raw.match_label === 'string' ? raw.match_label : null,
    level: typeof raw.level === 'string' ? raw.level : null,
    years: toFiniteNumber(raw.years),
    modelTitle: typeof raw.model_title === 'string' ? raw.model_title : null,
    jdCoverage: toFiniteNumber(raw.jd_coverage),
    extraSkills: toStringArray(raw.extra_skills),
    salaryPeriod: typeof raw.salary?.period === 'string' ? raw.salary.period : null,
    copilotInput:
      raw.copilot_input && typeof raw.copilot_input === 'object'
        ? raw.copilot_input
        : raw.copilotInput ?? null,
    isDemoData: Boolean(options.isDemoData),
    warnings,
  };
}

/**
 * Formats a currency amount safely without performing unverified conversions.
 * @param {number | null | undefined} amount
 * @param {string} currency
 * @returns {string}
 */
export function formatSalaryValue(amount, currency = APP_CONFIG.defaultCurrency) {
  if (amount === null || amount === undefined || !Number.isFinite(amount)) {
    return 'Not available';
  }
  try {
    return new Intl.NumberFormat('en-EG', {
      style: 'currency',
      currency,
      maximumFractionDigits: 0,
    }).format(amount);
  } catch {
    return `${Math.round(amount).toLocaleString()} ${currency}`;
  }
}

/**
 * Formats an ISO timestamp cleanly.
 * @param {string | null | undefined} iso
 * @returns {string}
 */
export function formatAnalysisDate(iso) {
  if (!iso) return 'Date unavailable';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return 'Date unavailable';
  return new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date);
}
