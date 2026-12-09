# Career Copilot Frontend

Frontend web application for **Career Copilot**, built with React, Vite, and Tailwind CSS for deployment on AWS Amplify Hosting.

All CV parsing, skill matching, salary prediction, generative AI, and persistence run on the AWS backend (API Gateway, Lambda, SageMaker, Amazon Bedrock, S3, and DynamoDB). The frontend communicates exclusively with HTTP API endpoints.

## Pages & Routes

- `/analyze` (default `/`) — Upload CV (PDF/DOCX), enter job description and optional role context, and submit for analysis.
- `/results` and `/results/:id` — Results dashboard showing estimated match score (0–100%), estimated salary range, matched skills, skill gaps, extracted CV profile summary, and next steps.
- `/prepare` and `/prepare/:id` — Cover letter generation/editing/export (`POST /generate-cover-letter`) and mock interview questions + skill development plan.
- `/history` — Lookup saved analyses by ID (`GET /results/{id}`), view current session analyses, or list saved history once a list endpoint is configured.
- `/account` — Session status and backend configuration overview.
- `/login` and `/register` — Modular auth screens backed by an isolated auth adapter seam (`src/services/authAdapter.js`).

## Local Setup

```bash
npm install
cp .env.example .env.local
npm run dev
```

Build for production:

```bash
npm run build
npm run preview
```

## Environment Variables

Set these in `.env.local` (git-ignored) for local development, and in **AWS Amplify Console > Hosting > Environment variables** for deployment. They are public in the browser bundle, so never put AWS keys or secrets here.

| Variable | Value |
| --- | --- |
| `VITE_API_BASE_URL` | API Gateway URL (HTTPS, no trailing slash) — ask the team |
| `VITE_AUTH_MODE` | `cognito` |
| `VITE_COGNITO_REGION` | `us-east-1` |
| `VITE_COGNITO_USER_POOL_ID` | from `backend/cognito_config.json` (`userPoolId`) |
| `VITE_COGNITO_CLIENT_ID` | from `backend/cognito_config.json` (`userPoolClientId`) |
| `VITE_HISTORY_LIST_ENDPOINT` | `/results` |
| `VITE_MAX_CV_SIZE_MB` | `5` |
| `VITE_ENABLE_DEV_DEMO` | `false` |

## Live API Contract (API Gateway HTTP API + Cognito JWT)

Every request sends `Authorization: Bearer <Cognito ID token>` (refreshed automatically). The user id is taken from the token on the server.

| Call | Body / Response |
| --- | --- |
| `POST /upload-cv` | `{ filename, file_base64 }` → `{ cv_id, cv_text, extraction_method }` (CV saved privately in S3) |
| `POST /analyze` | `{ cv_text, job_description, job_title?, level?, location?, work_setting?, company_size? }` → `{ analysis_id, cv, match, salary, copilot_input }` (saved in DynamoDB) |
| `GET /results` | the user's last 25 analyses |
| `GET /results/{id}` | one saved analysis |
| `DELETE /results/{id}` | delete one analysis |
| `DELETE /results` | delete all of the user's analyses and CV files |
| `POST /copilot/{cover_letter\|interview\|skill_plan}` | `analysis.copilot_input` + `{ tone, language }` → `{ text }` / `{ questions }` / `{ weeks }` (Amazon Bedrock + RAG + Guardrails) |

Mapping lives in `src/services/analysisApi.js` and `src/utils/analysisNormalizer.js`; Cognito sign-in/sign-up in `src/services/cognitoAuth.js`.

## AWS Amplify Hosting Deployment

1. Connect the GitHub repository in AWS Amplify Hosting; Amplify uses `amplify.yml` at the repository root.
2. Add all the variables from the table above under **Environment variables**.
3. Configure an SPA **Rewrite and redirect** rule in Amplify Hosting so client-side routes work on refresh:
   - Source address: `</^[^.]+$|\.(?!(css|gif|ico|jpg|js|png|txt|svg|woff|woff2|ttf|map|json)$)([^.]+$)/>`
   - Target address: `/index.html`
   - Type: `200 (Rewrite)`
