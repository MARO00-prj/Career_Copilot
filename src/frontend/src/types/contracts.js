/**
 * Provisional Type Definitions (JSDoc) for Career Copilot API Contracts.
 *
 * NOTE FOR BACKEND INTEGRATION:
 * These types reflect the documented architecture endpoints:
 *   - POST /upload-cv
 *   - POST /analyze
 *   - GET  /results/{id}
 *   - POST /generate-cover-letter
 * Exact request/response schemas should be confirmed against the Lambda / API Gateway OpenAPI spec
 * and updated in src/services/analysisApi.js and src/utils/analysisNormalizer.js.
 */

/**
 * @typedef {Object} UploadCVResponse
 * @property {string} cvId - Backend CV identifier or S3 object key.
 * @property {string} [s3Key] - Optional S3 key returned by /upload-cv.
 * @property {string} [fileName] - Echoed filename.
 */

/**
 * @typedef {Object} JobContextInput
 * @property {string} [jobTitle]
 * @property {string} [experienceLevel]
 * @property {string} [location]
 * @property {string} [workArrangement]
 * @property {string} [companySize]
 */

/**
 * @typedef {Object} SalaryEstimate
 * @property {number | null} min
 * @property {number | null} max
 * @property {number | null} average
 * @property {string} currency
 * @property {boolean} isCurrencyDefaulted
 */

/**
 * @typedef {Object} SkillGapItem
 * @property {string} name
 * @property {string} [priority]
 * @property {string} [context]
 */

/**
 * @typedef {Object} SkillsAnalysis
 * @property {string[] | null} matched - null if backend did not provide matched list.
 * @property {SkillGapItem[] | null} gaps - null if backend did not provide gaps list.
 */

/**
 * @typedef {Object} ExtractedProfile
 * @property {string[]} skills
 * @property {number | null} yearsOfExperience
 * @property {string | null} jobTitle
 * @property {string[]} education
 * @property {string | null} summary
 */

/**
 * @typedef {Object} InterviewQuestionItem
 * @property {string} question
 * @property {string | null} rationale
 */

/**
 * @typedef {Object} DevelopmentPlanStep
 * @property {string} title
 * @property {string | null} description
 */

/**
 * @typedef {Object} NormalizedAnalysis
 * @property {string} analysisId
 * @property {string | null} createdAt
 * @property {string | null} jobTitle
 * @property {string | null} location
 * @property {string | null} workArrangement
 * @property {number | null} matchScore - Clamped 0–100, or null if absent/invalid.
 * @property {boolean} matchScoreWasClamped
 * @property {SalaryEstimate | null} salary
 * @property {SkillsAnalysis} skills
 * @property {ExtractedProfile | null} profile
 * @property {string | null} coverLetter
 * @property {InterviewQuestionItem[]} interviewQuestions
 * @property {DevelopmentPlanStep[]} developmentPlan
 * @property {boolean} isDemoData
 * @property {string[]} warnings
 */

/**
 * @typedef {Object} HistoryListItem
 * @property {string} analysisId
 * @property {string | null} jobTitle
 * @property {string | null} createdAt
 * @property {number | null} matchScore
 * @property {SalaryEstimate | null} salary
 * @property {boolean} isDemoData
 */

/**
 * @typedef {Object} AuthUser
 * @property {string} id
 * @property {string} name
 * @property {string} email
 * @property {string} [targetRole]
 * @property {boolean} isDevSession
 */

export {};
