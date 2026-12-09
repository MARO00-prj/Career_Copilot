"""
Career Copilot - Salary Predictor: SageMaker inference script (scikit-learn container).

Model = Linear Regression on log(monthly total compensation, EGP), trained on EgyTech 2024.
Stored as salary_model.json (one-hot categories + coefficients) -> needs only numpy.

Request  (application/json):
  {"title": "Data Scientist", "level": "Mid", "years": 3,
   "languages": ["Python", "SQL"], "currency": "EGP", "work_setting": "Hybrid",
   "location": "Cairo", "company_size": "A Small and Medium Enterprise"}
  or {"instances": [ {...}, {...} ]} for a batch.

Response:
  {"salary_min": 23500, "salary_typical": 30500, "salary_max": 39500,
   "currency": "EGP", "period": "month", "inputs_used": {...}, "warnings": [...], "model": {...}}
"""
import json
import math
import os

import numpy as np

# Career Copilot's 8 target roles (+ common names) -> EgyTech survey titles the model knows
TITLE_ALIASES = {
    "data analyst": "Data Analytics", "business intelligence analyst": "Data Analytics",
    "bi analyst": "Data Analytics", "bi developer": "Data Analytics",
    "data scientist": "Data Scientist",
    "machine learning engineer": "AI & Automation Engineer", "ml engineer": "AI & Automation Engineer",
    "ai engineer": "AI & Automation Engineer",
    "data engineer": "Data Engineer",
    "python backend developer": "Backend Engineer", "backend developer": "Backend Engineer",
    "backend engineer": "Backend Engineer", "software engineer": "Backend Engineer",
    "mlops engineer": "DevOps / SRE / Platform", "devops engineer": "DevOps / SRE / Platform",
    "frontend developer": "Frontend Engineer", "full stack developer": "Full-stack Engineer",
    "full-stack developer": "Full-stack Engineer", "mobile developer": "Mobile Development Engineer",
    "flutter developer": "Mobile Development Engineer", "android developer": "Mobile Development Engineer",
    "ios developer": "Mobile Development Engineer", "qa engineer": "QA / SDET Engineer",
    "tester": "QA / SDET Engineer", "ui/ux designer": "UI/UX Designer/Engineer",
    "computer vision engineer": "R&D Engineer (Computer Vision, NLP, etc.)",
    "nlp engineer": "R&D Engineer (Computer Vision, NLP, etc.)",
}

LEVEL_ALIASES = {
    "intern": "Junior", "junior": "Junior", "entry": "Junior", "entry level": "Junior",
    "mid": "Mid", "mid-level": "Mid", "mid level": "Mid", "middle": "Mid", "intermediate": "Mid",
    "senior": "Senior", "sr": "Senior",
    "lead": "Lead / Staff", "team lead": "Lead / Staff", "staff": "Lead / Staff", "principal": "Lead / Staff",
    "lead / staff": "Lead / Staff",
    "manager": "Manager+", "manager+": "Manager+", "director": "Manager+", "head": "Manager+",
}
SIZE_ALIASES = {
    "startup": "A Start-up", "start-up": "A Start-up", "a start-up": "A Start-up",
    "small": "A Small and Medium Enterprise", "medium": "A Small and Medium Enterprise",
    "sme": "A Small and Medium Enterprise", "a small and medium enterprise": "A Small and Medium Enterprise",
    "large": "A Large Enterprise/Multinational Company", "enterprise": "A Large Enterprise/Multinational Company",
    "multinational": "A Large Enterprise/Multinational Company",
    "a large enterprise/multinational company": "A Large Enterprise/Multinational Company",
}
WORK_ALIASES = {"remote": "Remote/Egypt", "remote/egypt": "Remote/Egypt", "hybrid": "Hybrid",
                "office": "Office", "onsite": "Office", "on-site": "Office"}
CURRENCY_ALIASES = {"egp": "EGP", "usd": "Foreign", "eur": "Foreign", "foreign": "Foreign", "hybrid": "Hybrid"}

DEFAULTS = {"BusinessSize": "A Small and Medium Enterprise", "BusinessMarket": "Unknown",
            "BusinessFocus": "Product-based", "BusinessLine": "B2B", "WorkSetting": "Hybrid",
            "Location": "Cairo", "Currency": "EGP", "Degree": "Yes"}


# ---------------- SageMaker hooks ----------------
def model_fn(model_dir):
    with open(os.path.join(model_dir, "salary_model.json"), encoding="utf-8") as f:
        m = json.load(f)
    m["coef"] = np.array(m["coef"], dtype=float)
    return m


def input_fn(body, content_type="application/json"):
    if content_type != "application/json":
        raise ValueError(f"Unsupported content type: {content_type}")
    if isinstance(body, (bytes, bytearray)):
        body = body.decode("utf-8")
    return json.loads(body)


def predict_fn(data, model):
    if isinstance(data, dict) and "instances" in data:
        return {"predictions": [predict_one(x, model) for x in data["instances"]]}
    return predict_one(data, model)


def output_fn(prediction, accept="application/json"):
    return json.dumps(prediction), "application/json"


# ---------------- model logic ----------------
def _pick(value, allowed, aliases, default, field, warnings):
    if value is None or str(value).strip() == "":
        return default
    v = str(value).strip()
    if v in allowed:
        return v
    v2 = aliases.get(v.lower())
    if v2 in allowed:
        return v2
    for a in allowed:  # case-insensitive exact match
        if a.lower() == v.lower():
            return a
    warnings.append(f"Unknown {field} '{value}', used '{default}'")
    return default


def build_row(req, m, warnings):
    cats = m["categories"]
    title = _pick(req.get("title"), cats["Title"], TITLE_ALIASES, "Other", "title", warnings)
    level = _pick(req.get("level"), cats["Level"], LEVEL_ALIASES, "Mid", "level", warnings)
    try:
        years = max(0.0, min(float(req.get("years", 2)), 40.0))
    except (TypeError, ValueError):
        warnings.append(f"Invalid years '{req.get('years')}', used 2")
        years = 2.0
    langs_in = [str(x).strip() for x in (req.get("languages") or [])]
    lang_map = {l.lower(): l for l in m["top_languages"]}
    langs = sorted({lang_map[l.lower()] for l in langs_in if l.lower() in lang_map})

    row = dict(DEFAULTS)
    row.update({
        "Title": title, "Level": level,
        "BusinessSize": _pick(req.get("company_size"), cats["BusinessSize"], SIZE_ALIASES, DEFAULTS["BusinessSize"], "company_size", warnings),
        "WorkSetting": _pick(req.get("work_setting"), cats["WorkSetting"], WORK_ALIASES, DEFAULTS["WorkSetting"], "work_setting", warnings),
        "Location": _pick(req.get("location"), cats["Location"], {}, DEFAULTS["Location"], "location", warnings),
        "Currency": _pick(req.get("currency"), cats["Currency"], CURRENCY_ALIASES, DEFAULTS["Currency"], "currency", warnings),
        "log_years": math.log1p(years),
        "n_languages": len(langs_in),
    })
    for lang in m["top_languages"]:
        row[f"lang_{lang}"] = 1 if lang in langs else 0
    used = {"title_requested": req.get("title"), "title": title, "level": level, "years": years, "languages": langs,
            "company_size": row["BusinessSize"], "work_setting": row["WorkSetting"],
            "location": row["Location"], "currency": row["Currency"]}
    return row, used


def predict_one(req, m):
    warnings = []
    row, used = build_row(req, m, warnings)
    x = []
    for c in m["categorical_features"]:
        x.extend(1.0 if str(row[c]) == v else 0.0 for v in m["categories"][c])
    x.extend(float(row[c]) for c in m["numeric_features"])
    typical = float(math.exp(m["intercept"] + float(np.dot(m["coef"], np.array(x)))))
    lo, hi = m["range_ratios"]
    r = lambda v: int(round(v / 500.0) * 500)
    return {
        "salary_min": r(typical * lo), "salary_typical": r(typical), "salary_max": r(typical * hi),
        "currency": "EGP", "period": "month",
        "inputs_used": used, "warnings": warnings,
        "model": {"name": m["model_name"], "data": "EgyTech 2024 survey",
                  "test_mae_egp": m["test_scores"].get("MAE (EGP)"),
                  "within_25pct": m["test_scores"].get("Within 25%")},
    }
