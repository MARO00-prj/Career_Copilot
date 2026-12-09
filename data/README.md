# Data

| File | Source / description |
|---|---|
| `raw/egytech_participants_2024.csv` | EgyTech 2024 participants survey (https://api.egytech.fyi/participants) — training data for the salary model |
| `processed/egytech_clean.csv` | Cleaned EgyTech data (2,107 rows, 19 job titles) used by the final Linear Regression salary model |
| `processed/skills_taxonomy.json` | 55-skill taxonomy (33 core + 22 extended) with aliases, used by the CV parser and match engine |
| `processed/resumes_validation.csv` | 1,200 labelled CVs (80/20 split) to evaluate the CV parser |
| `processed/resumes_raw_tech.csv` | Raw tech CVs |
| `processed/jds_clean.csv` | Cleaned job descriptions |
| `processed/salary_*.csv` | Earlier salary pipeline (Kaggle + benchmark) kept for the first notebooks |
| `raw/job_title_mapping.csv`, `raw/data_dictionary.csv` | Title mapping and column dictionary |

Large raw Kaggle files (resume and AI-jobs datasets, > 50 MB) are not committed; the notebooks in `src/ml/notebooks` describe where they come from.
