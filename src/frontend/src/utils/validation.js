import { APP_CONFIG } from '../config/env.js';

/**
 * Formats byte sizes for display.
 * @param {number} bytes
 * @returns {string}
 */
export function formatFileSize(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

/**
 * Validates a CV file before upload.
 * @param {File | null | undefined} file
 * @returns {{ valid: boolean, error: string | null }}
 */
export function validateCvFile(file) {
  if (!file) {
    return { valid: false, error: 'Please select a CV file in PDF or DOCX format.' };
  }

  const lowerName = (file.name || '').toLowerCase();
  const hasValidExt = APP_CONFIG.acceptedCvExtensions.some((ext) => lowerName.endsWith(ext));
  const hasValidMime =
    !file.type || APP_CONFIG.acceptedCvMimeTypes.includes(file.type.toLowerCase());

  if (!hasValidExt || !hasValidMime) {
    return {
      valid: false,
      error: 'Unsupported file format. Please upload a text-based PDF or DOCX file.',
    };
  }

  if (file.size === 0) {
    return { valid: false, error: 'The selected file appears to be empty.' };
  }

  const maxBytes = APP_CONFIG.maxCvSizeMb * 1024 * 1024;
  if (file.size > maxBytes) {
    return {
      valid: false,
      error: `File exceeds the ${APP_CONFIG.maxCvSizeMb} MB size limit.`,
    };
  }

  return { valid: true, error: null };
}

/**
 * Validates job description input (trimmed).
 * @param {string} rawText
 * @returns {{ valid: boolean, trimmed: string, error: string | null }}
 */
export function validateJobDescription(rawText) {
  const trimmed = (rawText || '').trim();
  if (!trimmed) {
    return {
      valid: false,
      trimmed: '',
      error: 'Please paste a job description before running the analysis.',
    };
  }

  if (trimmed.length < APP_CONFIG.minJobDescriptionLength) {
    return {
      valid: false,
      trimmed,
      error: `Job description is too short. Please provide at least ${APP_CONFIG.minJobDescriptionLength} characters so skills and requirements can be evaluated.`,
    };
  }

  if (trimmed.length > APP_CONFIG.maxJobDescriptionLength) {
    return {
      valid: false,
      trimmed,
      error: `Job description exceeds the ${APP_CONFIG.maxJobDescriptionLength.toLocaleString()} character limit.`,
    };
  }

  return { valid: true, trimmed, error: null };
}

/**
 * Validates an email address.
 * @param {string} email
 * @returns {boolean}
 */
export function isValidEmail(email) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test((email || '').trim());
}
