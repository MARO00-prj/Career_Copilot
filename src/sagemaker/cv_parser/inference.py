"""
Career Copilot - CV Parser: SageMaker inference script.

Based on the team's step4_cv_parser.py (hybrid parser: taxonomy keyword matching + regex rules,
plus the custom spaCy NER model when it is packaged). Same output fields as step4, so the
Match Score engine (step5) and the Salary endpoint can use it directly.

- If the folder `spacy_ner/` is inside model.tar.gz AND spaCy is installed -> hybrid mode (NER + rules)
- Otherwise -> rules mode (taxonomy + regex). No extra packages, fast cold start (good for Serverless).

Request  (application/json):  {"cv_text": "<plain text>"}   ("text" is also accepted)
Response: skills, skills_display, languages, years_of_experience, experience_level, job_title,
          canonical_job_title, education, core_salary_skill_flags, contact_found, parser_mode
Personal contact details (email / phone) are never returned - only `contact_found: true/false`.
"""
import json
import os
import re
from datetime import date
from pathlib import Path

CURRENT_YEAR = date.today().year

EXPLICIT_EXP_RE = re.compile(
    r"(?:over\s+|more\s+than\s+|nearly\s+)?(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\s*"
    r"(?:of\s+)?(?:hands-on\s+|professional\s+|work\s+|relevant\s+|industry\s+)?(?:experience|exp)?",
    re.IGNORECASE,
)
DATE_RANGE_RE = re.compile(
    r"(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+)?((?:19|20)\d{2})\s*"
    r"(?:-|–|—|to)\s*"
    r"(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+)?((?:19|20)\d{2}|present|current|now)",
    re.IGNORECASE,
)
DEGREE_LEVEL_PATTERNS = [
    ("PhD", re.compile(r"\b(?:ph\.?d\.?|doctorate|doctor of philosophy)\b", re.I)),
    ("Master's", re.compile(r"\b(?:master'?s?|m\.?sc\.?|m\.?s\.?|mba|m\.?eng\.?)\b", re.I)),
    ("Bachelor's", re.compile(r"\b(?:bachelor'?s?|b\.?sc\.?|b\.?s\.?|b\.?eng\.?|b\.?tech\.?|b\.?a\.?)\b", re.I)),
    ("Diploma", re.compile(r"\b(?:diploma|associate'?s?)\b", re.I)),
    ("Certificate", re.compile(r"\b(?:certificate|certification)\b", re.I)),
    ("High School", re.compile(r"\b(?:high school|secondary school|ged)\b", re.I)),
]
HEADER_TITLE_RE = re.compile(
    r"^\s*([A-Z][A-Za-z0-9/&,\- ]{2,65}?)\s+"
    r"(?:Summary|Professional Summary|Executive Summary|Career Focus|Highlights|Profile|Objective|"
    r"Core Qualifications|Experience|Work History)\b"
)
BROAD_TITLE_RE = re.compile(
    r"\b((?:[A-Z][a-zA-Z0-9/+&.\-]+\s+){1,3}"
    r"(?:Engineer|Developer|Analyst|Scientist|Architect|Administrator|Manager|Specialist|"
    r"Consultant|Director|Coordinator|Technician|Designer|Programmer|Officer|Lead|Supervisor))\b"
)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE_RE = re.compile(r"(?:\+?20|0)1[0125]\d{8}\b|\+\d[\d\s-]{8,}\d")

# taxonomy skill -> programming language name used by the salary model
SKILL_TO_LANGUAGE = {
    "python": "Python", "sql": "SQL", "javascript": "JavaScript", "typescript": "TypeScript",
    "html_css": "HTML/CSS", "java": "Java", "csharp_dotnet": "C#", "cpp": "C/C++", "go": "Go",
    "kotlin": "Kotlin", "swift": "Swift", "ruby": "Ruby", "dart": "Dart", "php": "PHP",
}
DISPLAY = {"aws": "AWS", "ci_cd": "CI/CD", "llms": "LLMs", "nlp": "NLP", "sql": "SQL", "gcp": "GCP",
           "html_css": "HTML/CSS", "csharp_dotnet": "C#/.NET", "cpp": "C++", "node_js": "Node.js",
           "mlops": "MLOps", "mlflow": "MLflow", "power_bi": "Power BI", "rest_api": "REST APIs",
           "postgresql": "PostgreSQL", "mongodb": "MongoDB", "dynamodb": "DynamoDB", "dbt": "dbt",
           "fastapi": "FastAPI", "graphql": "GraphQL", "pytorch": "PyTorch", "numpy": "NumPy",
           "generative_ai": "Generative AI", "scikit-learn": "scikit-learn", "r": "R"}


# ---------------- SageMaker hooks ----------------
def model_fn(model_dir):
    base = Path(model_dir)
    with open(base / "skills_taxonomy.json", encoding="utf-8") as f:
        taxonomy = json.load(f)
    skill_regex = {
        canon: re.compile("|".join(r"(?<!\w)" + re.escape(a.lower()) + r"(?!\w)" for a in aliases), re.I)
        for canon, aliases in taxonomy["all_skills"].items()
    }
    nlp = None
    if (base / "spacy_ner").is_dir():
        try:
            import spacy  # only needed for hybrid mode
            nlp = spacy.load(base / "spacy_ner")
        except Exception as e:  # noqa: BLE001
            print("spaCy NER not loaded, using rules mode:", e)
    return {"nlp": nlp, "taxonomy": taxonomy, "skill_regex": skill_regex}


def input_fn(body, content_type="application/json"):
    if isinstance(body, (bytes, bytearray)):
        body = body.decode("utf-8")
    if content_type == "application/json":
        payload = json.loads(body)
        return payload.get("cv_text") or payload.get("text") or ""
    return str(body)


def predict_fn(cv_text, bundle):
    return parse_cv(cv_text, bundle)


def output_fn(prediction, accept="application/json"):
    return json.dumps(prediction, ensure_ascii=False), "application/json"


# ---------------- parsing logic (from step4_cv_parser.py) ----------------
def extract_skills(text, skill_regex):
    found = {s for s, pat in skill_regex.items() if pat.search(text)}
    # "go" is also an English word: keep it only when written Go / Golang
    if "go" in found and not re.search(r"\bGo(?:lang)?\b|\bgolang\b", text):
        found.discard("go")
    return found


def extract_years(text):
    explicit = [float(m.group(1)) for m in EXPLICIT_EXP_RE.finditer(text) if 0 < float(m.group(1)) <= 45]
    if explicit:
        return round(max(explicit), 1)
    intervals = []
    for m in DATE_RANGE_RE.finditer(text):
        s_yr, e_raw = int(m.group(1)), m.group(2).lower()
        e_yr = CURRENT_YEAR if e_raw in ("present", "current", "now") else int(e_raw)
        if 1980 <= s_yr <= e_yr <= CURRENT_YEAR and (e_yr - s_yr) <= 45:
            intervals.append((s_yr, e_yr))
    if not intervals:
        return 0.0
    intervals.sort()
    merged = [intervals[0]]
    for s, e in intervals[1:]:
        if s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    return round(float(sum(e - s for s, e in merged)), 1)


def experience_level(years):
    return "Junior" if years < 2.5 else ("Mid" if years < 5.0 else "Senior")


def extract_title(text, ner_titles):
    if ner_titles:
        raw = ner_titles[0]
    else:
        m1 = HEADER_TITLE_RE.search(text[:220])
        m2 = BROAD_TITLE_RE.search(text[:1000])
        raw = m1.group(1) if m1 else (m2.group(1) if m2 else "Entry Level Candidate")
    lines = [ln.strip() for ln in str(raw).splitlines() if ln.strip()]
    return lines[-1] if lines else "Entry Level Candidate"


def canonical_title(raw_title, skills):
    """Map any title to one of the 8 Career Copilot roles (same rules as step4)."""
    t = " " + str(raw_title or "").lower() + " "
    rules = [
        (["mlops", "ml ops", "devops", "site reliability", " sre "], "MLOps Engineer"),
        ([" ai ", "ai-", "artificial intelligence", "prompt", "nlp", "llm", "generative", "computer vision"], "AI Engineer"),
        (["machine learning", "ml engineer", "deep learning"], "Machine Learning Engineer"),
        (["data engineer", "big data", "etl", "analytics engineer"], "Data Engineer"),
        (["data scientist", "research scientist"], "Data Scientist"),
        (["business intelligence", " bi ", "power bi", "tableau"], "Business Intelligence Analyst"),
        (["data analyst", "business analyst", "market research", "financial analyst"], "Data Analyst"),
        (["backend", "python", "software", "full-stack", "full stack", "web developer"], "Python Backend Developer"),
    ]
    for keys, role in rules:
        if any(k in t for k in keys):
            return role
    s = set(skills)
    for keys, role in [({"llms", "generative_ai", "nlp"}, "AI Engineer"), ({"mlops", "kubernetes", "ci_cd"}, "MLOps Engineer"),
                       ({"pytorch", "tensorflow", "deep_learning"}, "Machine Learning Engineer"),
                       ({"spark", "airflow", "dbt"}, "Data Engineer"), ({"scikit-learn", "machine_learning"}, "Data Scientist"),
                       ({"power_bi", "tableau"}, "Business Intelligence Analyst"),
                       ({"django", "fastapi", "rest_api"}, "Python Backend Developer")]:
        if keys & s:
            return role
    return "Data Analyst"


def extract_education(text, ner_edus):
    combined = " ".join(ner_edus) + " " + text
    level = "Unknown"
    for lvl, pat in DEGREE_LEVEL_PATTERNS:
        if pat.search(combined):
            level = lvl
            break
    return {"level": level, "details": ner_edus[0].strip() if ner_edus else level}


def parse_cv(cv_text, bundle):
    text = str(cv_text or "")
    ner_skills, ner_titles, ner_edus = [], [], []
    if bundle["nlp"] is not None:
        doc = bundle["nlp"](text[:6000])
        ner_skills = [e.text for e in doc.ents if e.label_ == "SKILL"]
        ner_titles = [e.text for e in doc.ents if e.label_ == "JOB_TITLE"]
        ner_edus = [e.text for e in doc.ents if e.label_ == "EDUCATION"]

    found = extract_skills(text, bundle["skill_regex"])
    for ns in ner_skills:
        found |= extract_skills(ns, bundle["skill_regex"])
    skills = sorted(found)
    years = extract_years(text)
    raw_title = extract_title(text, ner_titles)
    core = list(bundle["taxonomy"].get("core_salary_skills", {}).keys())

    return {
        "skills": skills,
        "skills_display": [DISPLAY.get(s, s.replace("_", " ").title()) for s in skills],
        "languages": sorted({SKILL_TO_LANGUAGE[s] for s in skills if s in SKILL_TO_LANGUAGE}),
        "years_of_experience": years,
        "experience_level": experience_level(years),
        "job_title": raw_title,
        "canonical_job_title": canonical_title(raw_title, skills),
        "education": extract_education(text, ner_edus),
        "core_salary_skill_flags": {s: int(s in found) for s in core},
        "contact_found": bool(EMAIL_RE.search(text) or PHONE_RE.search(text)),
        "parser_mode": "hybrid-ner" if bundle["nlp"] is not None else "rules",
    }
