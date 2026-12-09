import { APP_CONFIG } from '../config/env.js';

/**
 * Minimal Amazon Cognito User Pools client (no extra npm packages).
 * Talks to the public Cognito Identity Provider endpoint with the app client id
 * (public client, no secret). Only the tokens are kept, in sessionStorage, so a
 * page refresh keeps you signed in but closing the tab signs you out.
 * Passwords are never stored.
 */

const STORAGE_KEY = 'career_copilot_cognito_session';

function endpoint() {
  return `https://cognito-idp.${APP_CONFIG.cognito.region}.amazonaws.com/`;
}

/** Human-friendly messages for common Cognito errors. */
const FRIENDLY = {
  NotAuthorizedException: 'Incorrect email or password.',
  UserNotFoundException: 'Incorrect email or password.',
  UserNotConfirmedException:
    'Your account is not confirmed yet. Enter the code we emailed you on the Create account page.',
  UsernameExistsException: 'An account with this email already exists. Try signing in.',
  InvalidPasswordException:
    'Password must be at least 8 characters and include upper-case, lower-case letters and a number.',
  CodeMismatchException: 'The verification code is incorrect.',
  ExpiredCodeException: 'The verification code has expired. Request a new one.',
  LimitExceededException: 'Too many attempts. Please wait a few minutes and try again.',
  TooManyRequestsException: 'Too many attempts. Please wait a few minutes and try again.',
  InvalidParameterException: 'Please check the information you entered.',
};

export class CognitoError extends Error {
  constructor(code, message) {
    super(FRIENDLY[code] || message || 'Authentication failed.');
    this.name = 'CognitoError';
    this.code = code;
  }
}

async function call(action, payload) {
  let res;
  try {
    res = await fetch(endpoint(), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/x-amz-json-1.1',
        'X-Amz-Target': `AWSCognitoIdentityProviderService.${action}`,
      },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new CognitoError('NetworkError', 'Unable to reach the sign-in service. Check your connection.');
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const code = String(data.__type || '').split('#').pop() || `HTTP_${res.status}`;
    throw new CognitoError(code, data.message);
  }
  return data;
}

/** Decodes the payload of a JWT (no signature check — API Gateway verifies it). */
export function decodeJwt(token) {
  try {
    const part = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    const json = decodeURIComponent(
      atob(part)
        .split('')
        .map((c) => `%${c.charCodeAt(0).toString(16).padStart(2, '0')}`)
        .join('')
    );
    return JSON.parse(json);
  } catch {
    return {};
  }
}

function saveSession(session) {
  try {
    if (session) sessionStorage.setItem(STORAGE_KEY, JSON.stringify(session));
    else sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // private mode / quota: the session simply lives for this page only
  }
}

function readSession() {
  try {
    return JSON.parse(sessionStorage.getItem(STORAGE_KEY) || 'null');
  } catch {
    return null;
  }
}

function sessionFromAuthResult(result, previous = null) {
  const idToken = result.IdToken;
  const claims = decodeJwt(idToken);
  return {
    idToken,
    accessToken: result.AccessToken || previous?.accessToken || null,
    refreshToken: result.RefreshToken || previous?.refreshToken || null,
    expiresAt: (claims.exp || 0) * 1000,
    username: previous?.username || claims.email,
  };
}

/** Builds the app's AuthUser from the ID token claims. */
export function userFromIdToken(idToken) {
  const c = decodeJwt(idToken);
  const email = String(c.email || '');
  return {
    id: String(c.sub || ''),
    name: String(c.name || email.split('@')[0] || 'User'),
    email,
    isDevSession: false,
  };
}

export async function cognitoSignIn(email, password) {
  const data = await call('InitiateAuth', {
    AuthFlow: 'USER_PASSWORD_AUTH',
    ClientId: APP_CONFIG.cognito.clientId,
    AuthParameters: { USERNAME: email, PASSWORD: password },
  });
  if (!data.AuthenticationResult) {
    throw new CognitoError(data.ChallengeName || 'Challenge', `Additional sign-in step required (${data.ChallengeName}).`);
  }
  const session = sessionFromAuthResult(data.AuthenticationResult, { username: email });
  saveSession(session);
  return session;
}

export async function cognitoSignUp({ email, password, name }) {
  const data = await call('SignUp', {
    ClientId: APP_CONFIG.cognito.clientId,
    Username: email,
    Password: password,
    UserAttributes: [
      { Name: 'email', Value: email },
      ...(name ? [{ Name: 'name', Value: name }] : []),
    ],
  });
  return { confirmed: Boolean(data.UserConfirmed), destination: data.CodeDeliveryDetails?.Destination || email };
}

export async function cognitoConfirmSignUp(email, code) {
  await call('ConfirmSignUp', {
    ClientId: APP_CONFIG.cognito.clientId,
    Username: email,
    ConfirmationCode: code.trim(),
  });
}

export async function cognitoResendCode(email) {
  await call('ResendConfirmationCode', { ClientId: APP_CONFIG.cognito.clientId, Username: email });
}

export function cognitoSignOut() {
  saveSession(null);
}

/** Returns the stored session (may be expired; use getValidIdToken for API calls). */
export function getStoredCognitoSession() {
  const s = readSession();
  return s && s.idToken ? s : null;
}

let refreshing = null;

/**
 * Returns a non-expired ID token, refreshing it with the refresh token when needed.
 * Returns null when nobody is signed in or the refresh token has expired.
 */
export async function getValidIdToken() {
  const s = getStoredCognitoSession();
  if (!s) return null;
  if (Date.now() < s.expiresAt - 60_000) return s.idToken;
  if (!s.refreshToken) return null;

  if (!refreshing) {
    refreshing = call('InitiateAuth', {
      AuthFlow: 'REFRESH_TOKEN_AUTH',
      ClientId: APP_CONFIG.cognito.clientId,
      AuthParameters: { REFRESH_TOKEN: s.refreshToken },
    })
      .then((data) => {
        const next = sessionFromAuthResult(data.AuthenticationResult, s);
        saveSession(next);
        return next.idToken;
      })
      .catch(() => {
        saveSession(null);
        return null;
      })
      .finally(() => {
        refreshing = null;
      });
  }
  return refreshing;
}

/** Access token (needed for password change / account deletion), refreshed if expired. */
async function getValidAccessToken() {
  await getValidIdToken(); // refreshes the whole session when needed
  return getStoredCognitoSession()?.accessToken || null;
}

export async function cognitoChangePassword(previousPassword, proposedPassword) {
  const token = await getValidAccessToken();
  if (!token) throw new CognitoError('NotAuthorizedException', 'Please sign in again.');
  await call('ChangePassword', {
    AccessToken: token,
    PreviousPassword: previousPassword,
    ProposedPassword: proposedPassword,
  });
}

/** Permanently deletes the signed-in Cognito user. */
export async function cognitoDeleteUser() {
  const token = await getValidAccessToken();
  if (!token) throw new CognitoError('NotAuthorizedException', 'Please sign in again.');
  await call('DeleteUser', { AccessToken: token });
  saveSession(null);
}
