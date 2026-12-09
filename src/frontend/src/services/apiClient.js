import { APP_CONFIG } from '../config/env.js';
import { getValidIdToken } from './cognitoAuth.js';

export class ApiError extends Error {
  /**
   * @param {string} message
   * @param {{ status?: number, code?: string, isNetworkError?: boolean, isTimeout?: boolean, isAuthExpired?: boolean }} [meta]
   */
  constructor(message, meta = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = meta.status ?? 0;
    this.code = meta.code ?? 'API_ERROR';
    this.isNetworkError = Boolean(meta.isNetworkError);
    this.isTimeout = Boolean(meta.isTimeout);
    this.isAuthExpired = Boolean(meta.isAuthExpired);
  }
}

/**
 * Maps HTTP status codes to safe, non-sensitive user messages.
 * @param {number} status
 * @param {string | null} backendMessage
 * @returns {string}
 */
function getFriendlyHttpMessage(status, backendMessage) {
  if (status === 401 || status === 403) {
    return 'Your session has expired or you are not authorized. Please sign in again.';
  }
  if (status === 404) {
    return 'The requested analysis or resource could not be found.';
  }
  if (status === 413) {
    return 'The uploaded file is larger than the server accepts.';
  }
  if (status === 422 || status === 400) {
    return backendMessage || 'Please check your input and try again.';
  }
  if (status === 503) {
    return backendMessage || 'The service is warming up. Please try again in a few seconds.';
  }
  if (status === 429) {
    return 'Too many requests right now. Please wait a moment and try again.';
  }
  if (status >= 500) {
    return 'The analysis service encountered an error. Please try again shortly.';
  }
  return backendMessage || `Request failed (${status}).`;
}

/**
 * Centralized HTTP request helper.
 * Never logs request bodies, CV files, tokens, or PII.
 *
 * @param {string} path
 * @param {{ method?: string, body?: BodyInit | null, headers?: Record<string, string>, token?: string | null, timeoutMs?: number, signal?: AbortSignal }} [options]
 */
export async function apiRequest(path, options = {}) {
  if (!APP_CONFIG.isApiConfigured) {
    throw new ApiError(
      'Backend API URL is not configured (VITE_API_BASE_URL).',
      { code: 'API_NOT_CONFIGURED' }
    );
  }

  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const url = `${APP_CONFIG.apiBaseUrl}${normalizedPath}`;
  const controller = new AbortController();
  const timeoutMs = options.timeoutMs ?? APP_CONFIG.requestTimeoutMs;

  const timer = setTimeout(() => controller.abort(), timeoutMs);
  if (options.signal) {
    options.signal.addEventListener('abort', () => controller.abort(), { once: true });
  }

  const headers = { ...(options.headers || {}) };
  // With Cognito, always send a fresh ID token (refreshed automatically when it expires).
  const token =
    APP_CONFIG.authMode === 'cognito' ? (await getValidIdToken()) || options.token : options.token;
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  let response;
  try {
    response = await fetch(url, {
      method: options.method || 'GET',
      headers,
      body: options.body ?? null,
      signal: controller.signal,
    });
  } catch (err) {
    clearTimeout(timer);
    if (err?.name === 'AbortError') {
      throw new ApiError(
        'The request timed out. Please check your connection and try again.',
        { code: 'TIMEOUT', isTimeout: true }
      );
    }
    throw new ApiError(
      'Unable to reach the Career Copilot service. Check your network connection or API configuration.',
      { code: 'NETWORK_ERROR', isNetworkError: true }
    );
  } finally {
    clearTimeout(timer);
  }

  const contentType = response.headers.get('content-type') || '';
  let parsedBody = null;

  if (response.status !== 204) {
    const rawText = await response.text().catch(() => '');
    if (rawText) {
      if (contentType.includes('application/json') || rawText.trim().startsWith('{') || rawText.trim().startsWith('[')) {
        try {
          parsedBody = JSON.parse(rawText);
        } catch {
          if (response.ok) {
            throw new ApiError(
              'Received an invalid response format from the server.',
              { status: response.status, code: 'MALFORMED_JSON' }
            );
          }
        }
      } else if (response.ok) {
        parsedBody = { text: rawText };
      }
    }
  }

  if (!response.ok) {
    // The Lambdas return { "error": "..." }; API Gateway itself returns { "message": "..." }
    const rawMessage =
      parsedBody && typeof parsedBody === 'object'
        ? parsedBody.error ?? parsedBody.message
        : null;
    const backendMessage = typeof rawMessage === 'string' ? rawMessage.slice(0, 200) : null;

    throw new ApiError(getFriendlyHttpMessage(response.status, backendMessage), {
      status: response.status,
      code: `HTTP_${response.status}`,
      isAuthExpired: response.status === 401 || response.status === 403,
    });
  }

  return parsedBody;
}
