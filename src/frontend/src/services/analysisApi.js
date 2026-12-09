import { APP_CONFIG } from '../config/env.js';
import { apiRequest, ApiError } from './apiClient.js';
import { normalizeAnalysisResult } from '../utils/analysisNormalizer.js';
import { getDemoAnalysisById, getDemoHistoryList, generateDemoCoverLetter } from './demoFixtures.js';
import { loadPrefs } from '../lib/preferences.js';

/**
 * Backend API Adapter for Career Copilot — matches the LIVE API Gateway (HTTP API, Cognito JWT):
 *
 *   POST   /upload-cv        { filename, file_base64 }            -> { cv_id, cv_text, extraction_method, ... }
 *   POST   /analyze          { cv_text, job_title, job_description, level?, location?, work_setting?, company_size? }
 *                                                                  -> { analysis_id, cv, match, salary, copilot_input, ... }
 *   GET    /results          (signed-in user's history)            -> { count, results: [...] }
 *   GET    /results/{id}                                           -> one saved analysis
 *   DELETE /results/{id}     delete one analysis
 *   DELETE /results          delete ALL of the user's analyses + uploaded CVs
 *   POST   /copilot/{type}   type = cover_letter | interview | skill_plan, body = analysis.copilot_input + options
 *
 * The user id always comes from the Cognito token on the server, never from the browser.
 */

export const API_ENDPOINTS = {
  uploadCv: '/upload-cv',
  analyze: '/analyze',
  results: '/results',
  resultById: (id) => `/results/${encodeURIComponent(id)}`,
  copilot: (type) => `/copilot/${type}`,
  listHistory: APP_CONFIG.historyListEndpoint || null,
};

// UI option values -> values the salary model understands
const LEVEL_MAP = { Junior: 'Junior', 'Mid-Level': 'Mid', Senior: 'Senior', Lead: 'Lead / Staff' };
const WORK_MAP = { 'On-site': 'Office', Hybrid: 'Hybrid', Remote: 'Remote' };
const SIZE_MAP = { Startup: 'startup', 'Mid-size': 'medium', Enterprise: 'enterprise' };
const LOCATION_MAP = { Cairo: 'Cairo', Giza: 'Giza', Alexandria: 'Alexandria', 'Remote (Egypt)': 'Other Egypt' };

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',', 2)[1] || '');
    reader.onerror = () => reject(new ApiError('Could not read the selected file.', { code: 'FILE_READ' }));
    reader.readAsDataURL(file);
  });
}

/**
 * Step 1: Upload the CV. The backend stores it privately in S3 and returns the extracted text.
 * The text is kept only in memory for the next step (never in browser storage).
 * @param {File} file
 * @param {{ token?: string | null }} [options]
 */
export async function uploadCv(file, options = {}) {
  const data = await apiRequest(API_ENDPOINTS.uploadCv, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ filename: file.name, file_base64: await fileToBase64(file) }),
    token: options.token,
    timeoutMs: 40000,
  });

  const cvText = String(data?.cv_text ?? data?.text ?? '').trim();
  if (!cvText) {
    throw new ApiError(
      'We could not read any text from this CV. Please upload a text-based PDF or DOCX.',
      { code: 'EMPTY_CV_TEXT' }
    );
  }

  return {
    cvId: String(data?.cv_id ?? data?.cvId ?? ''),
    s3Key: data?.s3_key ?? data?.s3Key ?? null,
    fileName: data?.filename ?? file.name,
    cvText,
    extractionMethod: data?.extraction_method ?? null,
  };
}

/**
 * Step 2: Run the full analysis (CV parser + match engine + salary model). Returns the saved result.
 */
export async function analyzeFit({ cvRef, jobDescription, context = {}, token = null }) {
  const payload = {
    cv_text: cvRef.cvText,
    job_description: jobDescription,
    ...(context.jobTitle?.trim() ? { job_title: context.jobTitle.trim() } : {}),
    ...(LEVEL_MAP[context.experienceLevel] ? { level: LEVEL_MAP[context.experienceLevel] } : {}),
    ...(LOCATION_MAP[context.location] ? { location: LOCATION_MAP[context.location] } : {}),
    ...(WORK_MAP[context.workArrangement] ? { work_setting: WORK_MAP[context.workArrangement] } : {}),
    ...(SIZE_MAP[context.companySize] ? { company_size: SIZE_MAP[context.companySize] } : {}),
  };

  const data = await apiRequest(API_ENDPOINTS.analyze, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    token,
    timeoutMs: 40000,
  });

  return {
    type: 'complete',
    analysis: normalizeAnalysisResult({
      ...data,
      location: context.location || undefined,
      work_arrangement: context.workArrangement || undefined,
    }),
  };
}

/** GET /results/{id} — one of the signed-in user's saved analyses. */
export async function getAnalysisResult(analysisId, options = {}) {
  if (options.allowDemo && APP_CONFIG.enableDevDemo) {
    const demo = getDemoAnalysisById(analysisId);
    if (demo) return demo;
  }

  const data = await apiRequest(API_ENDPOINTS.resultById(analysisId), {
    method: 'GET',
    token: options.token,
  });

  return normalizeAnalysisResult(data);
}

/** Body for POST /copilot/{type}, built from the analysis that /analyze returned. */
function copilotBody(analysis, extra = {}) {
  const input = analysis?.copilotInput;
  if (!input) {
    throw new ApiError(
      'This analysis has no data for the AI Copilot. Please run a new analysis.',
      { code: 'NO_COPILOT_INPUT' }
    );
  }
  return JSON.stringify({ ...input, language: loadPrefs().aiLanguage === 'ar' ? 'ar' : 'en', ...extra });
}

/**
 * POST /copilot/cover_letter (Amazon Bedrock + RAG + Guardrails).
 * @param {{ analysis: import('../types/contracts.js').NormalizedAnalysis, tone?: string, token?: string | null }} params
 */
export async function generateCoverLetter({ analysis, tone = 'professional', token = null }) {
  if (analysis?.isDemoData && APP_CONFIG.enableDevDemo) {
    return { coverLetter: generateDemoCoverLetter(analysis.analysisId, tone), isDemoData: true };
  }

  const data = await apiRequest(API_ENDPOINTS.copilot('cover_letter'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: copilotBody(analysis, { tone, length_words: 250 }),
    token,
    timeoutMs: 40000,
  });

  const letter = String(data?.text ?? data?.cover_letter ?? data?.coverLetter ?? '').trim();
  if (!letter) {
    throw new ApiError('The AI did not return a cover letter. Please try again.', {
      code: 'EMPTY_COVER_LETTER',
    });
  }
  return { coverLetter: letter, sources: data?.sources ?? [], isDemoData: false };
}

/** POST /copilot/interview -> [{ question, rationale, category }] */
export async function generateInterviewQuestions({ analysis, token = null }) {
  const data = await apiRequest(API_ENDPOINTS.copilot('interview'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: copilotBody(analysis),
    token,
    timeoutMs: 40000,
  });
  const questions = (Array.isArray(data?.questions) ? data.questions : [])
    .filter((q) => q && typeof q.question === 'string' && q.question.trim())
    .map((q) => ({
      question: q.question.trim(),
      rationale: typeof q.how_to_answer === 'string' ? q.how_to_answer.trim() || null : null,
      category: typeof q.category === 'string' ? q.category : null,
    }));
  if (!questions.length) {
    throw new ApiError('The AI did not return interview questions. Please try again.', {
      code: 'EMPTY_INTERVIEW',
    });
  }
  return { questions, sources: data?.sources ?? [] };
}

/** POST /copilot/skill_plan -> [{ title, description }] */
export async function generateSkillPlan({ analysis, token = null }) {
  const data = await apiRequest(API_ENDPOINTS.copilot('skill_plan'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: copilotBody(analysis),
    token,
    timeoutMs: 40000,
  });
  const steps = (Array.isArray(data?.weeks) ? data.weeks : [])
    .filter((w) => w && (w.skill || w.goal))
    .map((w) => ({
      weeks: w.weeks || '',
      skill: w.skill || '',
      goal: w.goal || '',
      project: w.project || '',
      resource: w.resource || '',
      title: [w.weeks, w.skill].filter(Boolean).join(' · '),
      description:
        [
          w.goal && `Goal: ${w.goal}`,
          w.project && `Project: ${w.project}`,
          w.resource && `Resource: ${w.resource}`,
        ]
          .filter(Boolean)
          .join('  •  ') || null,
    }));
  if (!steps.length) {
    throw new ApiError('The AI did not return a learning plan. Please try again.', {
      code: 'EMPTY_PLAN',
    });
  }
  return { steps, sources: data?.sources ?? [] };
}

/** GET /results — the signed-in user's last 25 analyses. */
export async function listAnalysisHistory(options = {}) {
  if (options.useDemoMode && APP_CONFIG.enableDevDemo && !APP_CONFIG.isApiConfigured) {
    return { configured: false, isDemoData: true, items: getDemoHistoryList() };
  }

  if (!API_ENDPOINTS.listHistory || !APP_CONFIG.isApiConfigured) {
    return { configured: false, isDemoData: false, items: [] };
  }

  const data = await apiRequest(API_ENDPOINTS.listHistory, {
    method: 'GET',
    token: options.token,
  });

  const rawItems = Array.isArray(data)
    ? data
    : Array.isArray(data?.results)
      ? data.results
      : Array.isArray(data?.items)
        ? data.items
        : [];

  const items = rawItems.map((entry) => {
    const n = normalizeAnalysisResult(entry);
    return {
      analysisId: n.analysisId,
      jobTitle: n.jobTitle,
      location: n.location,
      level: n.level,
      createdAt: n.createdAt,
      matchScore: n.matchScore,
      salary: n.salary,
      isDemoData: false,
    };
  });

  return { configured: true, isDemoData: false, items };
}

/** DELETE /results/{id} — deletes one of the user's analyses. */
export async function deleteAnalysis(analysisId, options = {}) {
  return apiRequest(API_ENDPOINTS.resultById(analysisId), { method: 'DELETE', token: options.token });
}

/** DELETE /results — deletes ALL of the user's analyses and uploaded CV files. */
export async function deleteAllUserData(options = {}) {
  return apiRequest(API_ENDPOINTS.results, { method: 'DELETE', token: options.token });
}
