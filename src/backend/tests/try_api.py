"""
Career Copilot - try the live API from your PC.

Run (from the backend folder):
    python try_api.py                 # uses the sample CV below
    python try_api.py my_cv.pdf       # uploads your own CV file (.pdf / .docx) - text is read on AWS
"""
import sys

from career_copilot_api import analyze, copilot, login, upload_cv

# ---------- 0. sign in (the API requires a Cognito login) ----------
login(input("Career Copilot e-mail: ").strip())

# ---------- 1. the CV (sample text, or a file passed on the command line) ----------
if len(sys.argv) > 1:
    up = upload_cv(sys.argv[1])
    print(f"Uploaded {sys.argv[1]} -> {len(up['text'].split())} words read with {up['method']}")
    cv_text = up["text"]
else:
    cv_text = """
Omar Hassan
Data Analyst
Summary: Data Analyst with 2 years of experience turning data into dashboards and insights.
Experience:
Data Analyst - Retail Co. (Jan 2024 - Present): SQL reports, Power BI dashboards, Excel automation.
Skills: Python, SQL, Pandas, Excel, Power BI, Statistics, Git
Education: B.Sc. in Commerce, Cairo University
"""

# ---------- 2. the job the user wants ----------
job_title = "Machine Learning Engineer"
job_description = """
We are hiring a Machine Learning Engineer to build and deploy ML models on AWS.
Requirements: Python, scikit-learn, SQL, Docker, AWS SageMaker, MLOps, Git, statistics.
"""

# ---------- 3. analyze: CV parser + match score + salary ----------
print("Analyzing... (first call can take ~15s while the endpoints wake up)\n")
report = analyze(cv_text, job_title, job_description)

cv, m, s = report["cv"], report["match"], report["salary"]
print(f"CV        : {cv['canonical_job_title']} | {cv['years_of_experience']} years | {cv['experience_level']}")
print(f"Skills    : {', '.join(cv['skills_display'])}")
print(f"Match     : {m['match_score']}%  ({m['label']})")
print(f"Matched   : {', '.join(m['matched_skills'])}")
print(f"Missing   : {', '.join(m['skill_gaps'])}")
print(f"Salary    : EGP {s['salary_min']:,} - {s['salary_max']:,} / month (typical {s['salary_typical']:,})")
print(f"Now worth : EGP {report['salary_current_profile']['salary_typical']:,} as {report['salary_current_profile']['title']}")

if report.get("analysis_id"):
    print(f"Saved as  : {report['analysis_id']}  (GET /results/<id> to read it back)")

# ---------- 4. copilot: skill plan (+ cover letter / interview if you want) ----------
print("\n6-week skill plan:")
plan = copilot("skill_plan", report)
for w in plan.get("weeks", []):
    print(f"  {w['weeks']:8s} {w['skill']:22s} -> {w['resource']}")

# letter = copilot("cover_letter", report); print(letter["text"])
# questions = copilot("interview", report)
# for q in questions["questions"]: print("-", q["question"])
