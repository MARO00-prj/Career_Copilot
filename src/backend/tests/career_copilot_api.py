"""
Career Copilot - Python client for the live API (use it in notebooks, scripts or tests).

    from career_copilot_api import login, upload_cv, analyze, copilot

    login("you@example.com")                 # asks for the password (hidden) - the API needs a Cognito login
    cv = upload_cv("my_cv.pdf")             # .pdf / .docx / .txt  -> text is extracted on AWS
    report = analyze(cv["text"], "Machine Learning Engineer", job_description_text)
    print(report["match"]["match_score"], report["salary"]["salary_typical"])

    letter = copilot("cover_letter", report)          # uses report["copilot_input"]
    plan   = copilot("skill_plan", report)
    qs     = copilot("interview", report)

Only uses the Python standard library for the HTTP calls (no extra installs).
"""
import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API_URL = "https://x0p8wx7vl8.execute-api.us-east-1.amazonaws.com"  # keep this URL inside the team
COGNITO_REGION = "us-east-1"
COGNITO_CLIENT_ID = "26cnugki6g8fjtdtmd0d16b1cq"  # public app client id (not a secret)
_TOKEN = None


def login(email, password=None):
    """Sign in with Cognito (e-mail + password). The token is kept in memory only."""
    global _TOKEN
    if password is None:
        import getpass
        password = getpass.getpass(f"Password for {email}: ")
    req = urllib.request.Request(
        f"https://cognito-idp.{COGNITO_REGION}.amazonaws.com/", method="POST",
        data=json.dumps({"AuthFlow": "USER_PASSWORD_AUTH", "ClientId": COGNITO_CLIENT_ID,
                         "AuthParameters": {"USERNAME": email, "PASSWORD": password}}).encode(),
        headers={"Content-Type": "application/x-amz-json-1.1",
                 "X-Amz-Target": "AWSCognitoIdentityProviderService.InitiateAuth"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            _TOKEN = json.loads(r.read())["AuthenticationResult"]["IdToken"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Login failed: {e.read().decode('utf-8', 'ignore')}") from None
    return True


def _headers(extra=None):
    h = {"Content-Type": "application/json"}
    if _TOKEN:
        h["Authorization"] = f"Bearer {_TOKEN}"
    h.update(extra or {})
    return h


def _get(path, timeout=30):
    try:
        with urllib.request.urlopen(urllib.request.Request(API_URL + path, headers=_headers()), timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')}") from None


def _post(path, body, timeout=60):
    req = urllib.request.Request(API_URL + path, data=json.dumps(body).encode("utf-8"),
                                 headers=_headers(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')}") from None


def upload_cv(path):
    """Upload a CV file (.pdf / .docx / .txt, max ~4 MB) -> AWS stores it privately and extracts the text.
    Returns the API response plus two easy keys: "text" (the CV text) and "method" (how it was read)."""
    p = Path(path)
    body = {"filename": p.name, "file_base64": base64.b64encode(p.read_bytes()).decode("ascii")}
    out = _post("/upload-cv", body)
    out["text"] = out.get("cv_text") or out.get("text", "")
    out["method"] = out.get("extraction_method") or out.get("method")
    return out


def analyze(cv_text, job_title, job_description="", **options):
    """CV + target job -> CV profile, match score, skill gaps, salary range (EGP / month).
    options: level, years, location, work_setting, company_size, currency"""
    return _post("/analyze", {"cv_text": cv_text, "job_title": job_title,
                              "job_description": job_description, **options})


def get_result(analysis_id):
    """Read back a saved analysis (DynamoDB) by its id - returned by analyze() as report["analysis_id"]."""
    return _get(f"/results/{analysis_id}")


def history():
    """All saved analyses of the signed-in user (History screen)."""
    return _get("/results")


def delete_result(analysis_id=None):
    """Delete one saved analysis, or ALL of the signed-in user's data when analysis_id is None."""
    path = f"/results/{analysis_id}" if analysis_id else "/results"
    req = urllib.request.Request(API_URL + path, method="DELETE", headers=_headers())
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')}") from None


def copilot(kind, report, tone="professional", length_words=250, language="en"):
    """kind = 'cover_letter' | 'interview' | 'skill_plan'. `report` = result of analyze()."""
    body = dict(report["copilot_input"], tone=tone, length_words=length_words, language=language)
    return _post(f"/copilot/{kind}", body)


def read_cv(path):
    """(Offline alternative) Read a CV file locally (.pdf needs `pypdf`, .docx needs `python-docx`)."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        return "\n".join((page.extract_text() or "") for page in PdfReader(str(p)).pages)
    if ext == ".docx":
        import docx
        return "\n".join(par.text for par in docx.Document(str(p)).paragraphs if par.text.strip())
    return p.read_text(encoding="utf-8", errors="ignore")


if __name__ == "__main__":
    login(input("Career Copilot e-mail: ").strip())
    demo_cv = ("Omar Hassan\nData Analyst Summary: Data Analyst with 2 years of experience. "
               "Skills: Python, SQL, Excel, Power BI, Pandas, Statistics. B.Sc. in Commerce, Cairo University.")
    jd = "Machine Learning Engineer: Python, scikit-learn, SQL, Docker, AWS SageMaker, MLOps, Git."
    r = analyze(demo_cv, "Machine Learning Engineer", jd)
    print("Match :", r["match"]["match_score"], "%", r["match"]["label"])
    print("Gaps  :", r["match"]["skill_gaps"])
    s = r["salary"]
    print(f"Salary: EGP {s['salary_min']:,} - {s['salary_max']:,} (typical {s['salary_typical']:,}) / month")
    plan = copilot("skill_plan", r)
    for w in plan.get("weeks", []):
        print(" -", w["weeks"], w["skill"], "->", w["resource"])
