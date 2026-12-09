"""
Career Copilot - /analyze Lambda (the main backend call of the app).

POST /analyze
{
  "cv_text": "<CV plain text>",
  "job_title": "Machine Learning Engineer",
  "job_description": "<job description text>",
  # optional (otherwise taken from the CV):
  "level": "Mid", "years": 3, "location": "Cairo", "work_setting": "Hybrid",
  "company_size": "A Small and Medium Enterprise", "currency": "EGP"
}

Flow:  CV Parser endpoint (SageMaker)  ->  Match Score engine (step5, cosine similarity, runs here)
       ->  Salary Predictor endpoint (SageMaker)  ->  one JSON for the Results screen.
The response also contains `copilot_input`, ready to send to POST /copilot/{type}.

Environment variables:
  CV_ENDPOINT      default career-copilot-cv-parser
  SALARY_ENDPOINT  default career-copilot-salary
"""
import json
import math
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import uuid
from datetime import datetime, timezone
from decimal import Decimal 

import boto3
from botocore.exceptions import ClientError

smr = boto3.client("sagemaker-runtime")
CV_ENDPOINT = os.environ.get("CV_ENDPOINT", "career-copilot-cv-parser")
SALARY_ENDPOINT = os.environ.get("SALARY_ENDPOINT", "career-copilot-salary")

CORS = {
    "Access-Control-Allow-Origin": "*",  # replace * with your Amplify URL in production
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Access-Control-Allow-Methods": "POST,OPTIONS",
    "Content-Type": "application/json",
}


# ---------------- Match Score Engine (team's step5_match_engine.py, same math, no numpy) ----------------
class MatchScoreEngine:
    def __init__(self, taxonomy_path):
        with open(taxonomy_path, "r", encoding="utf-8") as f:
            all_skills = json.load(f)["all_skills"]
        self.skill_names = sorted(all_skills.keys())
        self.skill_regex = {
            canon: re.compile("|".join(r"(?<!\w)" + re.escape(a.lower()) + r"(?!\w)" for a in aliases), re.I)
            for canon, aliases in all_skills.items()
        }

    def extract_skills(self, text):
        text = str(text or "")
        return sorted(s for s, pat in self.skill_regex.items() if pat.search(text))

    def score(self, cv_skills, jd_text_or_skills):
        known = set(self.skill_names)
        if isinstance(jd_text_or_skills, str):
            jd_set = set(self.extract_skills(jd_text_or_skills))
        else:
            jd_set = {s for s in jd_text_or_skills if s in known}
        cv_set = {s for s in cv_skills if s in known}
        matched, missing, extra = sorted(cv_set & jd_set), sorted(jd_set - cv_set), sorted(cv_set - jd_set)
        # cosine similarity of two binary skill vectors = |A ∩ B| / sqrt(|A| * |B|)
        denom = math.sqrt(len(cv_set) * len(jd_set))
        cosine_sim = len(matched) / denom if denom else 0.0
        coverage = len(matched) / len(jd_set) if jd_set else 0.0
        return {
            "match_score": round(cosine_sim * 100.0, 1),
            "cosine_similarity": round(cosine_sim, 4),
            "jd_coverage_pct": round(coverage * 100.0, 1),
            "matched_skills": matched,
            "skill_gaps": missing,
            "extra_skills": extra,
            "jd_extracted_skills": sorted(jd_set),
        }


ENGINE = MatchScoreEngine(Path(__file__).parent / "skills_taxonomy.json")


def match_label(score):
    if score >= 75:
        return "Strong match"
    if score >= 50:
        return "Good match"
    if score >= 30:
        return "Partial match"
    return "Low match"


# ---------------- helpers ----------------
def invoke(endpoint, payload):
    resp = smr.invoke_endpoint(EndpointName=endpoint, ContentType="application/json",
                               Accept="application/json", Body=json.dumps(payload))
    return json.loads(resp["Body"].read())


def respond(code, body):
    return {"statusCode": code, "headers": CORS, "body": json.dumps(body, ensure_ascii=False)}


def caller_id(event):
    """Cognito user id (sub) from the API Gateway JWT authorizer. None if the route has no authorizer."""
    claims = (((event.get("requestContext") or {}).get("authorizer") or {}).get("jwt") or {}).get("claims") or {}
    return claims.get("sub")


def cv_summary(cv):
    parts = []
    if cv.get("canonical_job_title"):
        parts.append(cv["canonical_job_title"])
    if cv.get("years_of_experience"):
        parts.append(f"{cv['years_of_experience']:g} years of experience")
    if cv.get("skills_display"):
        parts.append("skills: " + ", ".join(cv["skills_display"]))
    edu = (cv.get("education") or {}).get("level")
    if edu and edu != "Unknown":
        parts.append(f"education: {edu}")
    return "; ".join(parts)


# ---------------- handler ----------------
def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method") or event.get("httpMethod")
    if method == "OPTIONS":
        return respond(200, {})
    try:
        data = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return respond(400, {"error": "Body must be JSON"})

    cv_text = (data.get("cv_text") or "").strip()
    jd_text = (data.get("job_description") or "").strip()
    job_title = (data.get("job_title") or "").strip()
    if len(cv_text) < 30:
        return respond(400, {"error": "cv_text is required (plain text of the CV)"})
    if not jd_text and not job_title:
        return respond(400, {"error": "job_description or job_title is required"})

    try:
        # 1) CV Parser (SageMaker)
        cv = invoke(CV_ENDPOINT, {"cv_text": cv_text[:20000]})

        # 2) Match Score (runs here, team's step5 engine)
        match = ENGINE.score(cv.get("skills", []), jd_text or job_title)
        match["label"] = match_label(match["match_score"])

        # 3) Salary (SageMaker) for the TARGET job, at the candidate's level / experience
        years = data.get("years", cv.get("years_of_experience") or 0)
        salary_req = {
            "title": job_title or cv.get("canonical_job_title"),
            "level": data.get("level") or cv.get("experience_level"),
            "years": years,
            "languages": cv.get("languages", []),
            "location": data.get("location", "Cairo"),
            "work_setting": data.get("work_setting", "Hybrid"),
            "company_size": data.get("company_size"),
            "currency": data.get("currency", "EGP"),
        }
        # also: what the candidate's CURRENT profile is worth (runs in parallel)
        current_req = dict(salary_req, title=cv.get("canonical_job_title"))
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_target = pool.submit(invoke, SALARY_ENDPOINT, salary_req)
            f_current = pool.submit(invoke, SALARY_ENDPOINT, current_req)
            salary, salary_current = f_target.result(), f_current.result()

    except ClientError as e:
        code = e.response["Error"]["Code"]
        print("SageMaker error:", code, e)
        return respond(503, {"error": "Analysis service is warming up or unavailable. Please try again in a few seconds.",
                             "code": code})

    analysis_id = str(uuid.uuid4())
    # Signed-in user from the Cognito token; the body can no longer choose whose history this goes to
    user_id = caller_id(event) or str((data if isinstance(data, dict) else {}).get("user_id") or "anonymous")
    timestamp = datetime.now(timezone.utc).isoformat()

    result_dict = {
        "analysis_id": analysis_id,
        "user_id": user_id,
        "timestamp": timestamp,
        "job": {"title": job_title, "jd_skills": match["jd_extracted_skills"]},
        "cv": cv,
        "match": match,
        "salary": salary,
        "salary_current_profile": {k: salary_current.get(k) for k in ("salary_min", "salary_typical", "salary_max")}
                                  | {"title": salary_current.get("inputs_used", {}).get("title")},
        # ready to POST to /copilot/{cover_letter|interview|skill_plan}
        "copilot_input": {
            "job_title": job_title,
            "job_description": jd_text,
            "cv_summary": cv_summary(cv),
            "skills_matched": match["matched_skills"],
            "skills_missing": match["skill_gaps"],
        },
    }

    # Save structured outputs to DynamoDB (no raw CV text / no PII)
    try:
        ddb_table = boto3.resource("dynamodb").Table(os.environ.get("RESULTS_TABLE", "UserResults"))
        item_to_save = json.loads(json.dumps(result_dict), parse_float=Decimal)
        item_to_save.pop("cv_text", None)
        ddb_table.put_item(Item=item_to_save)
    except Exception as e:
        print("DynamoDB save error:", str(e))

    return respond(200, result_dict)