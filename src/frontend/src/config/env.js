/**
 * Centralized environment configuration for Career Copilot.
 * Never store or read AWS credentials or private secrets in frontend env vars.
 */

const env = import.meta.env || {};
const rawBaseUrl = (env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');
const parsedMaxSize = Number(env.VITE_MAX_CV_SIZE_MB);

export const APP_CONFIG = {
  appName: 'Career Copilot',
  apiBaseUrl: rawBaseUrl,
  isApiConfigured: Boolean(rawBaseUrl),
  requestTimeoutMs: 45000,
  maxCvSizeMb: Number.isFinite(parsedMaxSize) && parsedMaxSize > 0 ? parsedMaxSize : 5,
  acceptedCvExtensions: ['.pdf', '.docx'],
  acceptedCvMimeTypes: [
    'application/pdf',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  ],
  minJobDescriptionLength: 40,
  maxJobDescriptionLength: 15000,
  defaultCurrency: 'EGP',
  authMode: (env.VITE_AUTH_MODE || 'disabled').trim().toLowerCase(),
  cognito: {
    region: (env.VITE_COGNITO_REGION || 'us-east-1').trim(),
    userPoolId: (env.VITE_COGNITO_USER_POOL_ID || '').trim(),
    clientId: (env.VITE_COGNITO_CLIENT_ID || '').trim(),
  },
  authEndpoints: {
    login: (env.VITE_AUTH_LOGIN_ENDPOINT || '').trim(),
    register: (env.VITE_AUTH_REGISTER_ENDPOINT || '').trim(),
  },
  // The live backend exposes GET /results (the signed-in user's history)
  historyListEndpoint: (env.VITE_HISTORY_LIST_ENDPOINT ?? '/results').trim(),
  isDev: Boolean(env.DEV),
  enableDevDemo:
    Boolean(env.DEV) &&
    String(env.VITE_ENABLE_DEV_DEMO ?? 'true').toLowerCase() !== 'false',
};

/**
 * Validates transport security for deployed environments.
 * @returns {{ ok: boolean, warning: string | null }}
 */
export function checkApiTransportSecurity() {
  if (!APP_CONFIG.apiBaseUrl) {
    return { ok: false, warning: null };
  }
  const isHttps = APP_CONFIG.apiBaseUrl.startsWith('https://');
  const isLocalHttp =
    APP_CONFIG.apiBaseUrl.startsWith('http://localhost') ||
    APP_CONFIG.apiBaseUrl.startsWith('http://127.0.0.1');

  if (!APP_CONFIG.isDev && !isHttps && !isLocalHttp) {
    return {
      ok: false,
      warning: 'API base URL is not using HTTPS. Production deployments must use HTTPS.',
    };
  }
  return { ok: true, warning: null };
}
