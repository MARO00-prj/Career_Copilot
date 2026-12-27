# Career Copilot  DEPI Final Project

**AI-powered career & salary platform for tech job seekers in Egypt**
DEPI – Digital Egypt Pioneers Initiative · Round 5 · Track: **AWS Machine Learning** · Team **Applied AI**

🌐 Live website: **https://career-copilot-website.amplify.app/**

![Career Copilot infographic](infographic/Career_Copilot_DEPI_Infographic.png)

Upload a CV and a job description → get a **0–100% match score**, an **expected monthly salary range in EGP**, the **skills you have and miss**, and an AI **Application Copilot** that writes a tailored cover letter, prepares interview questions and builds a weekly skill plan.

---

## 📦 Deliverables

| Required item | Where |
|---|---|
| Project source code | [`src/`](src) |
| Presentation | [`presentation/Career_Copilot_Presentation.pptx`](presentation/Career_Copilot_Presentation.pptx) |
| Infographic | [`infographic/`](infographic) (PNG 2560×1440 + PPTX) |
| Project documentation | [`docs/Career_Copilot_Project_Documentation.docx`](docs/Career_Copilot_Project_Documentation.docx) (+ PDF) |
| Project proposal | [`docs/Career_Copilot_Project_Proposal.docx`](docs/Career_Copilot_Project_Proposal.docx) (+ PDF) |
| Designs & templates | [`designs/screens`](designs/screens), UML diagrams in [`docs/diagrams`](docs/diagrams) |
| Database | [`database/`](database) |
| Data & models | [`data/`](data), [`src/ml`](src/ml), [`src/sagemaker`](src/sagemaker) |

## 👥 Team Applied AI

| Member | Role |
|---|---|
| Marwan Kamal Hafez | Team Leader · AI & GenAI · Backend · Frontend |
| Amr Esam | AI Models & Backend |
| Ahmed Ismail | Cloud, Data & Security |
| Adam Salem | Cloud, Data & Security |
| Basmalla Hussien | Frontend, Cloud & Monitoring |

## 🧠 AI components

| Model | Technique | Output |
|---|---|---|
| CV Parser (NLP) | 55-skill taxonomy + regex rules (SageMaker Serverless) | skills, languages, years, level, title |
| Salary Predictor (ML) | Linear Regression on log monthly pay, EgyTech 2024 (SageMaker Serverless) | min / typical / max EGP per month |
| Match Score Engine | Cosine similarity on skill vectors (Lambda) | 0–100% + matched / missing skills |
| Generative AI layer | Amazon Bedrock Nova Lite + Knowledge Base (RAG) + Guardrails | cover letter, interview questions, skill plan |

Salary model on held-out test data: MAE 13,347 EGP/month · median error 29.5% · R² (log) 0.61.

## 🏗️ Architecture

![Architecture](docs/diagrams/architecture.png)

React (Vite + Tailwind) on **AWS Amplify** → **Amazon Cognito** sign-in → **API Gateway** HTTP API (JWT) → **AWS Lambda** (upload-cv, analyze, results, delete-user-data, genai) → **SageMaker** endpoints, **Bedrock**, **S3**, **DynamoDB**, **Textract** · monitored with **CloudWatch** alarms and a weekly PSI drift check.

## 📁 Repository structure

```
.
├── docs/            Project documentation, proposal, UML diagrams (+ Mermaid sources)
├── infographic/     One-slide roadmap infographic (PNG + PPTX)
├── presentation/    Final presentation + website QR code
├── designs/screens/ UI/UX screens (Figma exports)
├── database/        DynamoDB / S3 / Cognito data model
├── data/            Raw + processed datasets, skills taxonomy
└── src/
    ├── frontend/    React app (pages, components, services)
    ├── backend/
    │   ├── lambdas/ upload-cv, analyze, results, delete-user-data, drift-monitor
    │   ├── setup/   Cognito, API, monitoring and deploy scripts (run in AWS CloudShell)
    │   └── tests/   API smoke tests + sample CVs
    ├── genai/       Copilot Lambda (Bedrock + RAG + Guardrails), knowledge-base docs
    ├── sagemaker/   Inference code for the CV parser and salary endpoints
    └── ml/          Notebooks, training scripts, EDA reports, trained model
```

## 🚀 Run the frontend locally

**Requirements:** Node.js 18+ and npm. The backend runs on AWS (us-east-1).

```bash
cd src/frontend
npm install
cp .env.example .env.local     # then fill in the values (ask the team lead)
npm run dev                    # http://localhost:5173
```

| Variable | Meaning |
|---|---|
| `VITE_API_BASE_URL` | API Gateway URL |
| `VITE_AUTH_MODE` | `cognito` |
| `VITE_COGNITO_REGION` / `VITE_COGNITO_USER_POOL_ID` / `VITE_COGNITO_CLIENT_ID` | Cognito settings |
| `VITE_HISTORY_LIST_ENDPOINT` | `/results` |
| `VITE_MAX_CV_SIZE_MB` | `5` |

`.env.local` is never committed.

**Build & deploy:** `npm run build`, then upload a zip of `amplify.jsonc` + `dist/` to AWS Amplify (Deployments → Create deployment). `amplify.jsonc` sets `spa_fallback: "/index.html"` so deep links work.

## ☁️ Backend setup (AWS CloudShell, us-east-1)

| Step | Script |
|---|---|
| SageMaker endpoints | `src/sagemaker/deploy_endpoints.py` |
| Upload / analyze Lambdas | `src/backend/setup/deploy_upload_cv.py`, `deploy_analyze.py` |
| Cognito + JWT authorizer + delete routes | `src/backend/setup/cognito_setup.py`, `cognito_phase2.py` |
| Knowledge base (RAG) + Guardrails | `src/genai/rag_setup.sh`, `src/genai/guardrail_setup.sh` |
| GenAI Lambda update | `src/genai/update_copilot_lambda.py` |
| Monitoring + drift check | `src/backend/setup/monitoring_setup.py --email you@example.com` |

## 🔌 API

All routes need `Authorization: Bearer <Cognito ID token>`.

| Method | Route | Purpose |
|---|---|---|
| POST | `/upload-cv` | `{filename, file_base64}` → `{cv_id, cv_text, extraction_method}` |
| POST | `/analyze` | CV text + job description + context → full report |
| GET | `/results`, `/results/{id}` | History / one report |
| DELETE | `/results/{id}`, `/results` | Delete one / all my data |
| POST | `/copilot/{cover_letter\|interview\|skill_plan}` | Generate copilot content |

Full API documentation: section 4.8 of the project documentation.

## 🔒 Security & responsible AI

Cognito JWT on every route · user ID always from the token · private encrypted S3 · no raw CV text or contact details in DynamoDB · IAM least privilege per Lambda · Bedrock Guardrails + RAG grounding · “delete all my data” and “delete account”.
