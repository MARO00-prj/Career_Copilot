import { normalizeAnalysisResult } from '../utils/analysisNormalizer.js';

/**
 * Development-only sample fixtures.
 * NEVER used as production data or disguised as live backend persistence.
 * Only reachable when import.meta.env.DEV is true and user explicitly triggers Dev Demo Mode.
 */

const DEMO_ANALYSES = {
  'demo-fe-cairo-01': {
    analysisId: 'demo-fe-cairo-01',
    createdAt: '2026-11-28T10:30:00.000Z',
    jobTitle: 'Frontend React Developer',
    location: 'Cairo',
    workArrangement: 'Hybrid',
    matchScore: 82,
    salary: {
      min: 24000,
      average: 31000,
      max: 39000,
      currency: 'EGP',
    },
    skills: {
      matched: ['React', 'JavaScript (ES6+)', 'Tailwind CSS', 'Git', 'REST APIs', 'Vite'],
      gaps: [
        {
          name: 'TypeScript',
          priority: 'High',
          context: 'Listed as a bonus qualification in the job description and common in mid-level React teams.',
        },
        {
          name: 'AWS Amplify CI/CD',
          priority: 'Medium',
          context: 'Mentioned for deployment workflows.',
        },
        {
          name: 'Automated Component Testing',
          priority: 'Low',
          context: 'Helpful for validating UI regressions in production teams.',
        },
      ],
    },
    profile: {
      jobTitle: 'Junior-to-Mid Frontend Engineer',
      yearsOfExperience: 2.5,
      skills: ['React', 'JavaScript', 'HTML5', 'CSS3', 'Tailwind CSS', 'Git', 'Vite', 'Figma'],
      education: ['B.Sc. in Computer Science'],
      summary:
        'Frontend engineer focused on React interfaces, responsive layouts, and REST API integration.',
    },
    coverLetter: `Dear Hiring Team,

I am writing to express my interest in the Frontend React Developer position in Cairo. With over two years of hands-on experience building responsive React applications with Tailwind CSS and Vite, I enjoy turning complex workflows into clean, accessible interfaces.

In my recent projects, I integrated RESTful services, built reusable UI component systems, and collaborated across product and backend teams to deliver reliable web applications. I am also actively deepening my TypeScript and AWS Amplify deployment skills to contribute effectively to your CI/CD pipeline.

Thank you for considering my application. I would welcome the opportunity to discuss how my frontend background aligns with your team's goals.

Sincerely,
[Your Name]`,
    interviewQuestions: [
      {
        question: 'How do you structure API error handling and loading states across multi-step React forms?',
        rationale: 'Tests practical resilience when integrating with REST backends such as API Gateway.',
      },
      {
        question: 'What strategies do you use to keep Tailwind CSS components maintainable and accessible?',
        rationale: 'Assesses UI architecture, keyboard navigation, and contrast practices.',
      },
      {
        question: 'How would you safely migrate a JavaScript React codebase to TypeScript incrementally?',
        rationale: 'Directly probes your primary identified skill gap for this role.',
      },
    ],
    developmentPlan: [
      {
        title: 'Add TypeScript to a React + Vite project',
        description: 'Practice typing API responses, form validation helpers, and component props.',
      },
      {
        title: 'Configure an AWS Amplify GitHub deployment pipeline',
        description: 'Set up build specs, environment variables, and SPA rewrite rules.',
      },
      {
        title: 'Write integration tests for critical user flows',
        description: 'Cover file upload validation and API error fallback states.',
      },
    ],
  },
  'demo-ml-giza-02': {
    analysisId: 'demo-ml-giza-02',
    createdAt: '2026-11-24T14:15:00.000Z',
    jobTitle: 'Machine Learning Engineer',
    location: 'Giza',
    workArrangement: 'On-site',
    matchScore: 71,
    salary: {
      min: 32000,
      average: 41500,
      max: 52000,
      currency: 'EGP',
    },
    skills: {
      matched: ['Python', 'Scikit-learn', 'XGBoost', 'SQL', 'FastAPI'],
      gaps: [
        {
          name: 'AWS SageMaker Deployment',
          priority: 'High',
          context: 'Required for hosting real-time inference endpoints.',
        },
        {
          name: 'Docker & Model Monitoring',
          priority: 'Medium',
          context: 'Used to track drift and containerize serving pipelines.',
        },
      ],
    },
    profile: {
      jobTitle: 'Data & ML Practitioner',
      yearsOfExperience: 2,
      skills: ['Python', 'Pandas', 'Scikit-learn', 'XGBoost', 'FastAPI', 'SQL'],
      education: ['B.Sc. in Data Science & AI'],
      summary: 'ML practitioner experienced in tabular modeling and FastAPI model wrapping.',
    },
    coverLetter: null,
    interviewQuestions: [
      {
        question: 'How do you handle feature parity between offline XGBoost training and online inference?',
        rationale: 'Evaluates production ML reliability.',
      },
      {
        question: 'What metrics do you monitor once a regression model is deployed?',
        rationale: 'Explores model drift and latency awareness.',
      },
    ],
    developmentPlan: [
      {
        title: 'Package a scikit-learn/XGBoost model in Docker for SageMaker',
        description: 'Verify serialization, inference handler schema, and health checks.',
      },
    ],
  },
};

/**
 * Creates a dev-only sample analysis tailored with the submitted job title/location if provided.
 * @param {{ jobTitle?: string, location?: string, workArrangement?: string }} [context]
 */
export function createDemoAnalysis(context = {}) {
  const base = DEMO_ANALYSES['demo-fe-cairo-01'];
  return normalizeAnalysisResult(
    {
      ...base,
      analysisId: 'demo-fe-cairo-01',
      createdAt: new Date().toISOString(),
      jobTitle: context.jobTitle || base.jobTitle,
      location: context.location || base.location,
      workArrangement: context.workArrangement || base.workArrangement,
    },
    { isDemoData: true }
  );
}

/**
 * @param {string} id
 */
export function getDemoAnalysisById(id) {
  const item = DEMO_ANALYSES[id];
  if (!item) return null;
  return normalizeAnalysisResult(item, { isDemoData: true });
}

export function getDemoHistoryList() {
  return Object.values(DEMO_ANALYSES).map((item) => {
    const normalized = normalizeAnalysisResult(item, { isDemoData: true });
    return {
      analysisId: normalized.analysisId,
      jobTitle: normalized.jobTitle,
      createdAt: normalized.createdAt,
      matchScore: normalized.matchScore,
      salary: normalized.salary,
      isDemoData: true,
    };
  });
}

/**
 * @param {string} analysisId
 * @param {string} tone
 */
export function generateDemoCoverLetter(analysisId, tone = 'professional') {
  const base = DEMO_ANALYSES[analysisId] || DEMO_ANALYSES['demo-fe-cairo-01'];
  if (tone === 'concise') {
    return `Dear Hiring Team,

I am applying for the ${base.jobTitle} role (${base.location}). My experience with React, Tailwind CSS, and REST APIs aligns strongly with your requirements, and I am ready to contribute immediately while expanding my TypeScript and AWS Amplify workflows.

Thank you for your time and consideration.

Sincerely,
[Your Name]`;
  }
  return base.coverLetter || `Dear Hiring Team,\n\nI am excited to apply for the ${base.jobTitle} position...\n\nSincerely,\n[Your Name]`;
}
