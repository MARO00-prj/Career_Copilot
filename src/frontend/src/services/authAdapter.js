import { APP_CONFIG } from '../config/env.js';
import { apiRequest } from './apiClient.js';
import {
  cognitoConfirmSignUp,
  cognitoResendCode,
  cognitoSignIn,
  cognitoSignOut,
  cognitoSignUp,
  getStoredCognitoSession,
  userFromIdToken,
} from './cognitoAuth.js';

/**
 * Isolated Authentication Adapter.
 *
 * Architecture Note:
 * The Career Copilot architecture document does NOT yet specify an authentication
 * provider (e.g. Amazon Cognito User Pools) or auth endpoints.
 *
 * This module isolates auth behavior behind one seam:
 *   - Production / Configured Mode: When VITE_AUTH_MODE is 'custom' or 'cognito' and
 *     endpoints/provider are configured, calls real auth endpoints.
 *   - Unconfigured / Development Mode: Clearly labeled as development-only preview mode.
 *     Never stores passwords and never presents itself as secure production auth.
 */

const DEV_SESSION_STORAGE_KEY = 'career_copilot_dev_session';

export function isCognitoMode() {
  return (
    APP_CONFIG.authMode === 'cognito' &&
    Boolean(APP_CONFIG.cognito.clientId && APP_CONFIG.cognito.userPoolId)
  );
}

export function isAuthConfigured() {
  if (isCognitoMode()) return true;
  if (APP_CONFIG.authMode === 'custom') {
    return Boolean(
      APP_CONFIG.isApiConfigured &&
        APP_CONFIG.authEndpoints.login &&
        APP_CONFIG.authEndpoints.register
    );
  }
  return false;
}

export function getAuthStatusSummary() {
  if (isCognitoMode()) {
    return {
      configured: true,
      mode: 'cognito',
      label: 'Amazon Cognito (User Pool)',
    };
  }
  if (isAuthConfigured()) {
    return {
      configured: true,
      mode: APP_CONFIG.authMode,
      label: 'Configured Auth Provider',
    };
  }
  return {
    configured: false,
    mode: 'development-preview',
    label: 'Development-Only Mode (No Auth Provider Configured)',
  };
}

/**
 * Reads non-sensitive session metadata from sessionStorage (dev preview only).
 * Never persists passwords, tokens with raw secrets, or CV content.
 * @returns {import('../types/contracts.js').AuthUser | null}
 */
export function loadStoredSession() {
  if (isCognitoMode()) {
    const s = getStoredCognitoSession();
    return s ? userFromIdToken(s.idToken) : null;
  }
  try {
    const raw = sessionStorage.getItem(DEV_SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed.email !== 'string') return null;
    return parsed;
  } catch {
    return null;
  }
}

/**
 * @param {import('../types/contracts.js').AuthUser | null} user
 */
function persistSession(user) {
  try {
    if (!user) {
      sessionStorage.removeItem(DEV_SESSION_STORAGE_KEY);
    } else {
      sessionStorage.setItem(DEV_SESSION_STORAGE_KEY, JSON.stringify(user));
    }
  } catch {
    // Ignore storage quota or private browsing errors
  }
}

/**
 * Signs in via configured auth endpoint, or enters development-only preview session.
 * @param {{ email: string, password: string }} credentials
 * @returns {Promise<{ user: import('../types/contracts.js').AuthUser, token: string | null }>}
 */
export async function loginWithEmail({ email, password }) {
  const cleanEmail = email.trim();

  if (isCognitoMode()) {
    const session = await cognitoSignIn(cleanEmail, password);
    return { user: userFromIdToken(session.idToken), token: session.idToken };
  }

  if (isAuthConfigured()) {
    const data = await apiRequest(APP_CONFIG.authEndpoints.login, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: cleanEmail, password }),
    });
    const user = {
      id: String(data?.user?.id ?? data?.userId ?? 'authenticated'),
      name: String(data?.user?.name ?? cleanEmail.split('@')[0]),
      email: cleanEmail,
      targetRole: data?.user?.targetRole,
      isDevSession: false,
    };
    return {
      user,
      token: typeof data?.token === 'string' ? data.token : null,
    };
  }

  if (!APP_CONFIG.isDev) {
    throw new Error(
      'Authentication provider is not configured for this deployment. Contact your administrator to configure Cognito or auth endpoints.'
    );
  }

  // Development-only preview session (never validates against a server, never stores password)
  const localPart = cleanEmail.split('@')[0] || 'Developer';
  const displayName = localPart.charAt(0).toUpperCase() + localPart.slice(1);
  const devUser = {
    id: 'dev-preview-user',
    name: displayName,
    email: cleanEmail,
    isDevSession: true,
  };
  persistSession(devUser);
  return { user: devUser, token: null };
}

/**
 * Registers via configured auth endpoint, or creates a development-only preview session.
 * @param {{ fullName: string, email: string, password: string, targetRole?: string }} input
 * @returns {Promise<{ user: import('../types/contracts.js').AuthUser, token: string | null }>}
 */
export async function registerAccount({ fullName, email, password, targetRole }) {
  const cleanEmail = email.trim();
  const cleanName = fullName.trim();

  if (isCognitoMode()) {
    // Cognito e-mails a 6-digit code; the account is usable after confirmAccount().
    const res = await cognitoSignUp({ email: cleanEmail, password, name: cleanName });
    if (res.confirmed) {
      const session = await cognitoSignIn(cleanEmail, password);
      return { user: userFromIdToken(session.idToken), token: session.idToken, needsConfirmation: false };
    }
    return { user: null, token: null, needsConfirmation: true, destination: res.destination };
  }

  if (isAuthConfigured()) {
    const data = await apiRequest(APP_CONFIG.authEndpoints.register, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: cleanName,
        email: cleanEmail,
        password,
        target_role: targetRole,
      }),
    });
    const user = {
      id: String(data?.user?.id ?? data?.userId ?? 'authenticated'),
      name: cleanName,
      email: cleanEmail,
      targetRole,
      isDevSession: false,
    };
    return {
      user,
      token: typeof data?.token === 'string' ? data.token : null,
    };
  }

  if (!APP_CONFIG.isDev) {
    throw new Error(
      'Registration endpoint is not configured for this deployment. Configure an auth provider before enabling accounts.'
    );
  }

  const devUser = {
    id: 'dev-preview-user',
    name: cleanName,
    email: cleanEmail,
    targetRole,
    isDevSession: true,
  };
  persistSession(devUser);
  return { user: devUser, token: null };
}

/**
 * Confirms a new Cognito account with the e-mailed code, then signs in.
 * @param {{ email: string, code: string, password: string }} input
 */
export async function confirmAccount({ email, code, password }) {
  const cleanEmail = email.trim();
  await cognitoConfirmSignUp(cleanEmail, code);
  const session = await cognitoSignIn(cleanEmail, password);
  return { user: userFromIdToken(session.idToken), token: session.idToken };
}

export async function resendConfirmationCode(email) {
  await cognitoResendCode(email.trim());
}

export function logoutSession() {
  cognitoSignOut();
  persistSession(null);
}
