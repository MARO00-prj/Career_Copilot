/**
 * Small per-browser preferences (no personal data beyond what the user typed in Profile).
 * Stored in localStorage; every read is guarded so private mode never breaks the app.
 */
const KEY = 'career_copilot_prefs_v1';

const DEFAULTS = {
  theme: 'light', // 'light' | 'dark' | 'system'
  aiLanguage: 'en', // 'en' | 'ar' — language the AI Copilot writes in
  profile: {
    currentTitle: '',
    targetRole: '',
    level: '',
    years: '',
    location: '',
    workSetting: '',
  },
};

export function loadPrefs() {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || '{}');
    return { ...DEFAULTS, ...raw, profile: { ...DEFAULTS.profile, ...(raw.profile || {}) } };
  } catch {
    return { ...DEFAULTS };
  }
}

export function savePrefs(patch) {
  const next = { ...loadPrefs(), ...patch };
  try {
    localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    /* ignore */
  }
  applyTheme(next.theme);
  return next;
}

export function applyTheme(theme = loadPrefs().theme) {
  const dark =
    theme === 'dark' ||
    (theme === 'system' && window.matchMedia?.('(prefers-color-scheme: dark)').matches);
  document.documentElement.classList.toggle('dark', Boolean(dark));
}

/** Tracks which skill-plan tasks a user ticked, per analysis (local only). */
export function loadPlanProgress(analysisId) {
  try {
    return JSON.parse(localStorage.getItem(`cc_plan_${analysisId}`) || '{}');
  } catch {
    return {};
  }
}
export function savePlanProgress(analysisId, progress) {
  try {
    localStorage.setItem(`cc_plan_${analysisId}`, JSON.stringify(progress));
  } catch {
    /* ignore */
  }
}
