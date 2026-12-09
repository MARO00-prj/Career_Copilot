"""
Step 4 - Build, train, evaluate, and package the CV Parser (NLP).

Reads  : data/processed/skills_taxonomy.json
         data/processed/resumes_validation.csv   (1,200 labelled CVs -> 80/20 train/test)
         data/processed/resumes_raw_tech.csv     (569 real raw tech CVs)
Saves  : models/cv_parser/spacy_ner/             (trained spaCy NER model)
         models/cv_parser/skills_taxonomy.json   (copy for deployment)
         models/cv_parser/inference.py           (SageMaker real-time endpoint handler)
         models/cv_parser_model.tar.gz           (ready to upload to S3 / SageMaker)
         reports/10_cv_parser_evaluation.png
         reports/11_raw_cv_extraction_summary.png
         reports/cv_parser_summary.txt

Install once:  pip install spacy pypdf python-docx matplotlib pandas numpy
"""
import io
import json
import random
import re
import shutil
import tarfile
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import spacy
from spacy.training import Example
from spacy.util import minibatch

# =========================
# 1. PATHS & SETTINGS
# =========================
BASE_DIR = Path(__file__).resolve().parent
PROC_DIR = BASE_DIR / "data" / "processed"
REPORT_DIR = BASE_DIR / "reports"
MODEL_DIR = BASE_DIR / "models" / "cv_parser"
SPACY_DIR = MODEL_DIR / "spacy_ner"
TAR_PATH = BASE_DIR / "models" / "cv_parser_model.tar.gz"

REPORT_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR.mkdir(parents=True, exist_ok=True)

RANDOM_STATE = 42
CURRENT_YEAR = 2026
N_EPOCHS = 8

EGYPT_COLOR, KAGGLE_COLOR, GREEN = "#257de0", "#f47230", "#2ca02c"
plt.rcParams.update({
    "figure.dpi": 110, "savefig.dpi": 150, "font.size": 10,
    "axes.titlesize": 12, "axes.titleweight": "bold",
    "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#bbbbbb",
    "axes.grid": True, "grid.color": "#e6e6e6", "axes.axisbelow": True, "legend.frameon": False,
})

summary_lines = []


def log(line=""):
    print(line)
    summary_lines.append(line)


# =========================
# 2. LOAD TAXONOMY & COMPILE REGEX RULES
# =========================
with open(PROC_DIR / "skills_taxonomy.json", "r", encoding="utf-8") as f:
    TAXONOMY = json.load(f)

ALL_SKILLS = TAXONOMY["all_skills"]
CORE_SKILLS = list(TAXONOMY["core_salary_skills"].keys())

SKILL_REGEX = {
    canon: re.compile(
        "|".join(r"(?<!\w)" + re.escape(a.lower()) + r"(?!\w)" for a in aliases),
        flags=re.IGNORECASE,
    )
    for canon, aliases in ALL_SKILLS.items()
}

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
    r"(?:Summary|Professional Summary|Executive Summary|Career Focus|Highlights|Profile|Objective|Core Qualifications|Experience|Work History)\b"
)

BROAD_TITLE_RE = re.compile(
    r"\b((?:[A-Z][a-zA-Z0-9/+&.\-]+\s+){1,3}"
    r"(?:Engineer|Developer|Analyst|Scientist|Architect|Administrator|Manager|Specialist|"
    r"Consultant|Director|Coordinator|Technician|Designer|Programmer|Officer|Lead|Supervisor))\b"
)


# =========================
# 3. PDF / DOCX TEXT EXTRACTION
# =========================
def extract_text_from_file(file_path_or_bytes, filename: str = "") -> str:
    """Extract clean plain text from a PDF, DOCX, or TXT CV (path or raw bytes)."""
    if isinstance(file_path_or_bytes, (str, Path)):
        path = Path(file_path_or_bytes)
        ext = path.suffix.lower()
        data = path.read_bytes()
    else:
        ext = Path(filename).suffix.lower()
        data = file_path_or_bytes

    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
    elif ext == ".docx":
        import docx
        doc = docx.Document(io.BytesIO(data))
        parts = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(c.text.strip() for c in row.cells if c.text.strip()))
        text = "\n".join(parts)
    else:
        text = data.decode("utf-8", errors="ignore")

    return re.sub(r"[ \t]+", " ", text).strip()


# =========================
# 4. CORE EXTRACTION HELPERS
# =========================
def extract_skills_regex(text: str) -> list:
    text = str(text or "")
    return sorted(skill for skill, pat in SKILL_REGEX.items() if pat.search(text))


def extract_years_experience(text: str, current_year: int = CURRENT_YEAR) -> float:
    text = str(text or "")
    explicit = [float(m.group(1)) for m in EXPLICIT_EXP_RE.finditer(text) if float(m.group(1)) <= 45]
    if explicit:
        return round(max(explicit), 1)

    intervals = []
    for m in DATE_RANGE_RE.finditer(text):
        s_yr = int(m.group(1))
        e_raw = m.group(2).lower()
        e_yr = current_year if e_raw in ("present", "current", "now") else int(e_raw)
        if 1980 <= s_yr <= e_yr <= current_year and (e_yr - s_yr) <= 45:
            intervals.append((s_yr, e_yr))

    if intervals:
        intervals.sort()
        merged = [intervals[0]]
        for s, e in intervals[1:]:
            if s <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))
        return round(float(sum(e - s for s, e in merged)), 1)

    return 0.0


def infer_experience_level(years: float) -> str:
    if years < 2.5:
        return "Junior"
    if years < 5.0:
        return "Mid"
    return "Senior"


def extract_education(text: str, ner_edus: list) -> dict:
    combined = " ".join(ner_edus) + " " + str(text or "")
    level = "Unknown"
    for lvl, pat in DEGREE_LEVEL_PATTERNS:
        if pat.search(combined):
            level = lvl
            break
    details = ner_edus[0].strip() if ner_edus else level
    return {"level": level, "details": details}


def clean_title(raw: str) -> str:
    lines = [ln.strip() for ln in str(raw).splitlines() if ln.strip()]
    return lines[-1] if lines else "Entry Level Candidate"


def extract_job_title(text: str, ner_titles: list) -> str:
    if ner_titles:
        return clean_title(ner_titles[0])
    text_s = str(text or "")
    m1 = HEADER_TITLE_RE.search(text_s[:220])
    if m1:
        return clean_title(m1.group(1))
    m2 = BROAD_TITLE_RE.search(text_s[:1000])
    if m2:
        return clean_title(m2.group(1))
    return "Entry Level Candidate"


def map_to_canonical_salary_title(raw_title: str, skills: list) -> str:
    """Map any extracted title to one of the 8 canonical titles expected by salary_model.pkl."""
    t = str(raw_title or "").lower()
    if any(k in t for k in ["mlops", "ml ops", "devops", "site reliability", "sre"]):
        return "MLOps Engineer"
    if any(k in t for k in ["ai ", "ai-", "artificial intelligence", "prompt", "nlp", "llm", "generative", "computer vision"]):
        return "AI Engineer"
    if any(k in t for k in ["machine learning", "ml engineer", "deep learning"]):
        return "Machine Learning Engineer"
    if any(k in t for k in ["data engineer", "big data", "etl", "analytics engineer"]):
        return "Data Engineer"
    if any(k in t for k in ["data scientist", "research scientist"]):
        return "Data Scientist"
    if any(k in t for k in ["business intelligence", "bi ", "power bi", "tableau"]):
        return "Business Intelligence Analyst"
    if any(k in t for k in ["data analyst", "business analyst", "market research", "financial analyst"]):
        return "Data Analyst"
    if any(k in t for k in ["backend", "python", "software", "full-stack", "full stack", "web developer"]):
        return "Python Backend Developer"

    s_set = set(skills)
    if {"llms", "generative_ai", "nlp"} & s_set:
        return "AI Engineer"
    if {"mlops", "kubernetes", "ci_cd"} & s_set:
        return "MLOps Engineer"
    if {"pytorch", "tensorflow", "deep_learning"} & s_set:
        return "Machine Learning Engineer"
    if {"spark", "airflow", "dbt"} & s_set:
        return "Data Engineer"
    if {"scikit-learn", "machine_learning"} & s_set:
        return "Data Scientist"
    if {"power_bi", "tableau"} & s_set:
        return "Business Intelligence Analyst"
    if {"django", "fastapi", "rest_api"} & s_set:
        return "Python Backend Developer"
    return "Data Analyst"


def parse_cv(nlp, raw_text: str) -> dict:
    """Full hybrid CV Parser: spaCy NER + taxonomy keyword matching + regex rules."""
    text = str(raw_text or "")
    doc = nlp(text[:6000])
    ner_skills = [e.text for e in doc.ents if e.label_ == "SKILL"]
    ner_titles = [e.text for e in doc.ents if e.label_ == "JOB_TITLE"]
    ner_edus = [e.text for e in doc.ents if e.label_ == "EDUCATION"]

    skills_set = set(extract_skills_regex(text))
    for ns in ner_skills:
        skills_set.update(extract_skills_regex(ns))
    skills = sorted(skills_set)

    years = extract_years_experience(text)
    raw_title = extract_job_title(text, ner_titles)
    canonical_title = map_to_canonical_salary_title(raw_title, skills)
    education = extract_education(text, ner_edus)

    return {
        "skills": skills,
        "core_salary_skill_flags": {s: int(s in skills_set) for s in CORE_SKILLS},
        "years_of_experience": years,
        "experience_level": infer_experience_level(years),
        "job_title": raw_title,
        "canonical_job_title": canonical_title,
        "education": education,
    }


# =========================
# 5. BUILD SPACY NER TRAINING DATA FROM resumes_validation.csv (80/20 SPLIT)
# =========================
def render_cv_with_spans(row, rng: random.Random):
    name = str(row["Name"])
    title = str(row["Current_Job_Title"]) if pd.notna(row["Current_Job_Title"]) else "Entry Level Candidate"
    exp = int(row["Experience_Years"]) if pd.notna(row["Experience_Years"]) else 0
    degree = str(row["Degrees"]) if pd.notna(row["Degrees"]) else str(row["Education_Level"])
    inst = str(row["Institute_Name"]) if pd.notna(row["Institute_Name"]) else ""
    grad = int(row["Graduation_Year"]) if pd.notna(row["Graduation_Year"]) else 2022
    skills_raw = [s.strip() for s in str(row["Skills"]).split(",") if s.strip()]
    prev_titles = str(row["Previous_Job_Titles"]) if pd.notna(row["Previous_Job_Titles"]) else ""

    template_id = rng.choice([0, 1, 2])
    if exp == 0:
        exp_phrase = rng.choice([
            "Fresh graduate with 0 years of experience.",
            "Entry-level candidate (0 years experience).",
            "Recent graduate looking to start a professional career.",
        ])
    else:
        start_yr = max(2005, CURRENT_YEAR - exp)
        exp_phrase = rng.choice([
            f"Experienced professional with {exp}+ years of experience.",
            f"Work History: {title} ({start_yr} - Present), {exp} years of hands-on experience.",
            f"Professional Experience ({exp} years): {title} from Jan {start_yr} to Current.",
        ])

    prev_line = f"\nPrevious Roles: {prev_titles}" if prev_titles else ""
    skills_str = ", ".join(skills_raw)
    if template_id == 0:
        text = (
            f"{name}\n{title}\n\n"
            f"Summary: {exp_phrase}{prev_line}\n\n"
            f"Education: {degree}, {inst} ({grad})\n\n"
            f"Technical Skills: {skills_str}"
        )
    elif template_id == 1:
        text = (
            f"RESUME - {name}\nCurrent Role: {title}\n"
            f"Profile: {exp_phrase}{prev_line}\n"
            f"Skills: {skills_str}\n"
            f"Academic Background: {degree} at {inst}, Class of {grad}"
        )
    else:
        text = (
            f"{name} | {title}\n"
            f"{exp_phrase}{prev_line}\n"
            f"Core Competencies: {skills_str}\n"
            f"Education\n{degree} - {inst} ({grad})"
        )

    candidates = []
    if title != "Entry Level Candidate":
        m = re.search(re.escape(title), text)
        if m:
            candidates.append((m.start(), m.end(), "JOB_TITLE"))
    if degree and degree != "nan":
        m = re.search(re.escape(degree), text)
        if m:
            candidates.append((m.start(), m.end(), "EDUCATION"))
    for sk in skills_raw:
        if any(p.search(sk) for p in SKILL_REGEX.values()):
            m = re.search(r"(?<!\w)" + re.escape(sk) + r"(?!\w)", text)
            if m:
                candidates.append((m.start(), m.end(), "SKILL"))

    candidates.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    entities, last_end = [], -1
    for start, end, label in candidates:
        if start >= last_end:
            entities.append((start, end, label))
            last_end = end

    return text, {"entities": entities}


def train_spacy_ner(train_data: list):
    nlp = spacy.blank("en")
    ner = nlp.add_pipe("ner")
    for label in ["SKILL", "JOB_TITLE", "EDUCATION"]:
        ner.add_label(label)

    examples = [Example.from_dict(nlp.make_doc(text), ann) for text, ann in train_data]
    optimizer = nlp.begin_training()

    for epoch in range(N_EPOCHS):
        random.Random(RANDOM_STATE + epoch).shuffle(examples)
        losses = {}
        for batch in minibatch(examples, size=32):
            nlp.update(batch, drop=0.25, sgd=optimizer, losses=losses)
        log(f"  Epoch {epoch + 1}/{N_EPOCHS} | NER Loss: {losses.get('ner', 0):.2f}")

    return nlp


# =========================
# 6. PACKAGE FOR SAGEMAKER REAL-TIME ENDPOINT
# =========================
INFERENCE_SCRIPT = '''"""SageMaker real-time inference handler for Career Copilot CV Parser."""
import json
import re
from pathlib import Path
import spacy

EXPLICIT_EXP_RE = re.compile(
    r"(?:over\\s+|more\\s+than\\s+|nearly\\s+)?(\\d{1,2}(?:\\.\\d)?)\\s*\\+?\\s*(?:years?|yrs?)\\s*"
    r"(?:of\\s+)?(?:hands-on\\s+|professional\\s+|work\\s+|relevant\\s+|industry\\s+)?(?:experience|exp)?",
    re.IGNORECASE,
)
DATE_RANGE_RE = re.compile(
    r"(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\\.?\\s+)?((?:19|20)\\d{2})\\s*"
    r"(?:-|–|—|to)\\s*"
    r"(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\\.?\\s+)?((?:19|20)\\d{2}|present|current|now)",
    re.IGNORECASE,
)
DEGREE_LEVEL_PATTERNS = [
    ("PhD", re.compile(r"\\b(?:ph\\.?d\\.?|doctorate|doctor of philosophy)\\b", re.I)),
    ("Master's", re.compile(r"\\b(?:master'?s?|m\\.?sc\\.?|m\\.?s\\.?|mba|m\\.?eng\\.?)\\b", re.I)),
    ("Bachelor's", re.compile(r"\\b(?:bachelor'?s?|b\\.?sc\\.?|b\\.?s\\.?|b\\.?eng\\.?|b\\.?tech\\.?|b\\.?a\\.?)\\b", re.I)),
    ("Diploma", re.compile(r"\\b(?:diploma|associate'?s?)\\b", re.I)),
    ("Certificate", re.compile(r"\\b(?:certificate|certification)\\b", re.I)),
    ("High School", re.compile(r"\\b(?:high school|secondary school|ged)\\b", re.I)),
]
HEADER_TITLE_RE = re.compile(
    r"^\\s*([A-Z][A-Za-z0-9/&,\\- ]{2,65}?)\\s+"
    r"(?:Summary|Professional Summary|Executive Summary|Career Focus|Highlights|Profile|Objective|Core Qualifications|Experience|Work History)\\b"
)
BROAD_TITLE_RE = re.compile(
    r"\\b((?:[A-Z][a-zA-Z0-9/+&.\\-]+\\s+){1,3}"
    r"(?:Engineer|Developer|Analyst|Scientist|Architect|Administrator|Manager|Specialist|"
    r"Consultant|Director|Coordinator|Technician|Designer|Programmer|Officer|Lead|Supervisor))\\b"
)


def model_fn(model_dir):
    base = Path(model_dir)
    nlp = spacy.load(base / "spacy_ner")
    with open(base / "skills_taxonomy.json", "r", encoding="utf-8") as f:
        taxonomy = json.load(f)
    skill_regex = {
        canon: re.compile("|".join(r"(?<!\\w)" + re.escape(a.lower()) + r"(?!\\w)" for a in aliases), re.I)
        for canon, aliases in taxonomy["all_skills"].items()
    }
    return {"nlp": nlp, "taxonomy": taxonomy, "skill_regex": skill_regex}


def input_fn(request_body, request_content_type="application/json"):
    if request_content_type == "application/json":
        payload = json.loads(request_body)
        return payload.get("cv_text", "")
    return str(request_body)


def predict_fn(cv_text, model_bundle):
    nlp = model_bundle["nlp"]
    skill_regex = model_bundle["skill_regex"]
    core_skills = list(model_bundle["taxonomy"]["core_salary_skills"].keys())

    text = str(cv_text or "")
    doc = nlp(text[:6000])
    ner_skills = [e.text for e in doc.ents if e.label_ == "SKILL"]
    ner_titles = [e.text for e in doc.ents if e.label_ == "JOB_TITLE"]
    ner_edus = [e.text for e in doc.ents if e.label_ == "EDUCATION"]

    found = {s for s, pat in skill_regex.items() if pat.search(text)}
    for ns in ner_skills:
        found.update(s for s, pat in skill_regex.items() if pat.search(ns))
    skills = sorted(found)

    explicit = [float(m.group(1)) for m in EXPLICIT_EXP_RE.finditer(text) if float(m.group(1)) <= 45]
    if explicit:
        years = round(max(explicit), 1)
    else:
        intervals = []
        for m in DATE_RANGE_RE.finditer(text):
            s_yr = int(m.group(1))
            e_raw = m.group(2).lower()
            e_yr = 2026 if e_raw in ("present", "current", "now") else int(e_raw)
            if 1980 <= s_yr <= e_yr <= 2026 and (e_yr - s_yr) <= 45:
                intervals.append((s_yr, e_yr))
        if intervals:
            intervals.sort()
            merged = [intervals[0]]
            for s, e in intervals[1:]:
                if s <= merged[-1][1]:
                    merged[-1] = (merged[-1][0], max(merged[-1][1], e))
                else:
                    merged.append((s, e))
            years = round(float(sum(e - s for s, e in merged)), 1)
        else:
            years = 0.0

    exp_level = "Junior" if years < 2.5 else ("Mid" if years < 5.0 else "Senior")

    if ner_titles:
        raw_title = ner_titles[0]
    else:
        m1 = HEADER_TITLE_RE.search(text[:220])
        m2 = BROAD_TITLE_RE.search(text[:1000])
        raw_title = m1.group(1) if m1 else (m2.group(1) if m2 else "Entry Level Candidate")

    lines = [ln.strip() for ln in str(raw_title).splitlines() if ln.strip()]
    raw_title = lines[-1] if lines else "Entry Level Candidate"
    
    combined_edu = " ".join(ner_edus) + " " + text
    edu_level = "Unknown"
    for lvl, pat in DEGREE_LEVEL_PATTERNS:
        if pat.search(combined_edu):
            edu_level = lvl
            break

    return {
        "skills": skills,
        "core_salary_skill_flags": {s: int(s in found) for s in core_skills},
        "years_of_experience": years,
        "experience_level": exp_level,
        "job_title": raw_title,
        "education": {"level": edu_level, "details": ner_edus[0].strip() if ner_edus else edu_level},
    }


def output_fn(prediction, response_content_type="application/json"):
    return json.dumps(prediction, ensure_ascii=False)
'''


def package_for_sagemaker(nlp):
    if SPACY_DIR.exists():
        shutil.rmtree(SPACY_DIR)
    nlp.to_disk(SPACY_DIR)
    shutil.copy(PROC_DIR / "skills_taxonomy.json", MODEL_DIR / "skills_taxonomy.json")
    (MODEL_DIR / "inference.py").write_text(INFERENCE_SCRIPT, encoding="utf-8")

    with tarfile.open(TAR_PATH, "w:gz") as tar:
        tar.add(SPACY_DIR, arcname="spacy_ner")
        tar.add(MODEL_DIR / "skills_taxonomy.json", arcname="skills_taxonomy.json")
        tar.add(MODEL_DIR / "inference.py", arcname="code/inference.py")

    size_mb = TAR_PATH.stat().st_size / (1024 * 1024)
    log(f"  -> Saved spaCy NER model  : {SPACY_DIR}")
    log(f"  -> Saved SageMaker package: {TAR_PATH} ({size_mb:.2f} MB)")


# =========================
# 7. MAIN: TRAIN, EVALUATE, PLOT & PACKAGE
# =========================
if __name__ == "__main__":
    log("=" * 70)
    log("CAREER COPILOT - STEP 4 CV PARSER (spaCy NER + TAXONOMY + REGEX)")
    log("=" * 70)

    val_df = pd.read_csv(PROC_DIR / "resumes_validation.csv")
    raw_df = pd.read_csv(PROC_DIR / "resumes_raw_tech.csv")
    raw_df["Resume_str"] = raw_df["Resume_str"].fillna("").astype(str)

    rng = random.Random(RANDOM_STATE)
    indices = list(range(len(val_df)))
    rng.shuffle(indices)
    split_pt = int(0.80 * len(indices))
    train_idx, test_idx = indices[:split_pt], indices[split_pt:]

    train_data = [render_cv_with_spans(val_df.iloc[i], rng) for i in train_idx]
    test_data = [render_cv_with_spans(val_df.iloc[i], rng) for i in test_idx]

    log(f"\n[1] Training custom spaCy NER on {len(train_data)} CVs (240 held out for test)...")
    nlp = train_spacy_ner(train_data)

    # Evaluate on held-out 240 labelled CVs
    log("\n[2] Evaluating on 240 held-out labelled CVs...")
    tp = fp = fn = 0
    ner_tp = ner_fp = ner_fn = 0
    exp_exact = exp_within_1 = edu_exact = title_exact = title_total = 0

    for idx, (cv_text, _) in zip(test_idx, test_data):
        row = val_df.iloc[idx]
        parsed = parse_cv(nlp, cv_text)
        doc = nlp(cv_text)

        true_skills = set(extract_skills_regex(row["Skills"]))
        pred_skills = set(parsed["skills"])
        tp += len(pred_skills & true_skills)
        fp += len(pred_skills - true_skills)
        fn += len(true_skills - pred_skills)

        ner_sk = set()
        for e in doc.ents:
            if e.label_ == "SKILL":
                ner_sk.update(extract_skills_regex(e.text))
        ner_tp += len(ner_sk & true_skills)
        ner_fp += len(ner_sk - true_skills)
        ner_fn += len(true_skills - ner_sk)

        true_exp = float(row["Experience_Years"])
        if abs(parsed["years_of_experience"] - true_exp) < 0.01:
            exp_exact += 1
        if abs(parsed["years_of_experience"] - true_exp) <= 1.0:
            exp_within_1 += 1

        if parsed["education"]["level"] == str(row["Education_Level"]):
            edu_exact += 1

        true_title = str(row["Current_Job_Title"])
        if true_title != "Entry Level Candidate":
            title_total += 1
            if parsed["job_title"].lower() == true_title.lower():
                title_exact += 1

    def prf(t, f_p, f_n):
        p = t / (t + f_p) if (t + f_p) else 0.0
        r = t / (t + f_n) if (t + f_n) else 0.0
        f1 = 2 * p * r / (p + r) if (p + r) else 0.0
        return p, r, f1

    hp, hr, hf1 = prf(tp, fp, fn)
    np_, nr, nf1 = prf(ner_tp, ner_fp, ner_fn)
    exp_acc = exp_exact / len(test_idx)
    edu_acc = edu_exact / len(test_idx)
    title_acc = title_exact / title_total

    log(f"  Skills (Pure NER) -> Precision: {np_:.3f} | Recall: {nr:.3f} | F1: {nf1:.3f}")
    log(f"  Skills (Hybrid)   -> Precision: {hp:.3f} | Recall: {hr:.3f} | F1: {hf1:.3f} (TP={tp}, FP={fp}, FN={fn})")
    log(f"  Experience Years  -> Exact: {exp_acc*100:.1f}% | Within ±1 yr: {exp_within_1/len(test_idx)*100:.1f}%")
    log(f"  Education Level   -> Accuracy: {edu_acc*100:.1f}%")
    log(f"  Job Title         -> Accuracy (non-entry): {title_acc*100:.1f}% ({title_exact}/{title_total})")

    # Evaluate coverage on 568 non-empty real raw tech CVs
    log("\n[3] Testing on real unstructured CVs (resumes_raw_tech.csv)...")
    raw_non_empty = [t for t in raw_df["Resume_str"] if t.strip()]
    raw_skill_counts, raw_exp_vals = [], []
    raw_exp_found = raw_edu_found = raw_title_found = 0
    skill_freq = {}

    for text in raw_non_empty:
        res = parse_cv(nlp, text)
        raw_skill_counts.append(len(res["skills"]))
        for s in res["skills"]:
            skill_freq[s] = skill_freq.get(s, 0) + 1
        if res["years_of_experience"] > 0:
            raw_exp_found += 1
            raw_exp_vals.append(res["years_of_experience"])
        if res["education"]["level"] != "Unknown":
            raw_edu_found += 1
        if res["job_title"] != "Entry Level Candidate":
            raw_title_found += 1

    n_raw = len(raw_non_empty)
    raw_skills_pct = np.mean([c > 0 for c in raw_skill_counts]) * 100
    raw_exp_pct = raw_exp_found / n_raw * 100
    raw_edu_pct = raw_edu_found / n_raw * 100
    raw_title_pct = raw_title_found / n_raw * 100

    log(f"  Non-empty raw CVs   : {n_raw}")
    log(f"  >=1 taxonomy skill  : {raw_skills_pct:.1f}% (avg {np.mean(raw_skill_counts):.2f} skills/CV)")
    log(f"  Experience (>0 yrs) : {raw_exp_pct:.1f}% (median {np.median(raw_exp_vals):.1f} yrs)")
    log(f"  Education detected  : {raw_edu_pct:.1f}%")
    log(f"  Job title detected  : {raw_title_pct:.1f}%")

    # Sanity check on a realistic Egyptian AI Engineer CV
    sample_cv = """
    Amr Essam
    AI Engineer | Cairo, Egypt

    Summary: AI Engineer with 2.5 years of hands-on experience building LLM pipelines, RAG systems,
    and ML models in Python on AWS.

    Experience:
    AI Engineer - Tech Solutions (Jan 2024 - Present)
    - Built CV parsing and FastAPI microservices deployed with Docker on AWS Lambda and SageMaker.
    - Trained XGBoost and PyTorch models using Scikit-learn, Pandas, and SQL.

    Education:
    Bachelor's in Computer Science and Artificial Intelligence, Minia University (2026)

    Skills: Python, PyTorch, NLP, LLMs, LangChain, FastAPI, Docker, AWS, SQL, Git, Linux
    """
    log("\n[4] Sanity check on sample CV:")
    sample_out = parse_cv(nlp, sample_cv)
    log(json.dumps({k: v for k, v in sample_out.items() if k != "core_salary_skill_flags"}, indent=2))

    # Package for SageMaker
    log("\n[5] Packaging model for SageMaker...")
    package_for_sagemaker(nlp)

    # Chart 10: Held-out validation scores vs Raw CV extraction coverage
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    m_labels = ["Skills F1\n(Hybrid)", "Skills F1\n(Pure NER)", "Experience\nExact", "Education\nLevel", "Job Title\nExact"]
    m_vals = [hf1 * 100, nf1 * 100, exp_acc * 100, edu_acc * 100, title_acc * 100]
    axes[0].barh(m_labels, m_vals, color=EGYPT_COLOR, edgecolor="white", linewidth=1)
    for yi, v in enumerate(m_vals):
        axes[0].text(v + 1, yi, f"{v:.1f}%", va="center", fontsize=9)
    axes[0].set_xlim(0, 112)
    axes[0].set_xlabel("Score (%)")
    axes[0].set_title("Held-out labelled CVs (n=240)", loc="left")
    axes[0].grid(axis="y", visible=False)

    r_labels = ["Education\ndetected", "Job title\ndetected", "Experience\ndetected", ">=1 Tech\nskill found"]
    r_vals = [raw_edu_pct, raw_title_pct, raw_exp_pct, raw_skills_pct]
    axes[1].barh(r_labels, r_vals, color=KAGGLE_COLOR, edgecolor="white", linewidth=1)
    for yi, v in enumerate(r_vals):
        axes[1].text(v + 1, yi, f"{v:.1f}%", va="center", fontsize=9)
    axes[1].set_xlim(0, 112)
    axes[1].set_xlabel("Extraction coverage (%)")
    axes[1].set_title(f"Real raw unstructured CVs (n={n_raw})", loc="left")
    axes[1].grid(axis="y", visible=False)

    fig.suptitle("10. CV Parser evaluation and real-CV extraction coverage", fontsize=13, fontweight="bold", x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(REPORT_DIR / "10_cv_parser_evaluation.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)

    # Chart 11: Top 15 extracted skills on real raw CVs
    top_skills = pd.Series(skill_freq).sort_values().tail(15)
    fig, ax = plt.subplots(figsize=(9.5, 5.2))
    ax.barh(top_skills.index, top_skills.values, color=EGYPT_COLOR, edgecolor="white", linewidth=1)
    for yi, v in enumerate(top_skills.values):
        ax.text(v + 2, yi, str(int(v)), va="center", fontsize=9)
    ax.set_xlabel("Number of raw CVs mentioning skill")
    ax.set_xlim(0, top_skills.max() * 1.15)
    ax.grid(axis="y", visible=False)
    ax.set_title(f"11. Top 15 skills extracted from real raw CVs (n={n_raw})", loc="left")
    fig.tight_layout()
    fig.savefig(REPORT_DIR / "11_raw_cv_extraction_summary.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)

    (REPORT_DIR / "cv_parser_summary.txt").write_text("\n".join(summary_lines), encoding="utf-8")
    print(f"\nStep 4 Complete! Artifacts in {MODEL_DIR}, package at {TAR_PATH}, charts in {REPORT_DIR}")