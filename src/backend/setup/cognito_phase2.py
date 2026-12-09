"""
Career Copilot - Cognito PHASE 2: lock the API with login.

1. Updates the team's Lambdas (analyze, upload-cv, results, delete-user-data) so the user id comes
   from the Cognito token (not from the request) -> users only see / delete their OWN data
2. Adds the delete routes:  DELETE /results  (all my data)  and  DELETE /results/{id}  (one analysis)
3. Updates CORS (GET, POST, DELETE + Authorization header)
4. Attaches the JWT authorizer to EVERY route -> requests without a valid login token get 401
5. Tests: no token -> 401, then signs in (password typed here, hidden) and runs the full flow

Run in AWS CloudShell from this folder (needs ../cognito_config.json or the same folder):
    python3 cognito_phase2.py --email you@example.com
Undo (open the API again, e.g. before a demo if the frontend has no login yet):
    python3 cognito_phase2.py --rollback
"""
import argparse
import base64
import getpass
import io
import json
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

HERE = Path(__file__).parent
CFG_FILE = next((p for p in (HERE / "cognito_config.json", HERE.parent / "cognito_config.json",
                             Path.home() / "cognito_config.json") if p.exists()), None)
if not CFG_FILE:
    raise SystemExit("cognito_config.json not found (run cognito_setup.py first)")
CFG = json.loads(CFG_FILE.read_text())
REGION, API_ID, AUTH_ID, CLIENT_ID = CFG["region"], CFG["apiId"], CFG["authorizerId"], CFG["userPoolClientId"]
URL = CFG["apiUrl"]
LAMBDAS = ["career-copilot-analyze", "career-copilot-upload-cv", "career-copilot-results",
           "career-copilot-delete-user-data"]
DELETE_FN = "career-copilot-delete-user-data"

s = boto3.Session(region_name=REGION)
lam, apigw, idp, sts = s.client("lambda"), s.client("apigatewayv2"), s.client("cognito-idp"), s.client("sts")
ACCOUNT = sts.get_caller_identity()["Account"]


def log(m):
    print(m, flush=True)


def update_lambdas():
    log("== 1/5 Updating Lambda code (user id from the login token)")
    for fn in LAMBDAS:
        folder = HERE / fn
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for f in folder.iterdir():
                if f.is_file():
                    z.write(f, f.name)
        lam.update_function_code(FunctionName=fn, ZipFile=buf.getvalue())
        lam.get_waiter("function_updated_v2").wait(FunctionName=fn)
        log(f"   updated {fn}")


def add_delete_routes():
    log("== 2/5 Delete routes")
    fn_arn = lam.get_function(FunctionName=DELETE_FN)["Configuration"]["FunctionArn"]
    routes = {r["RouteKey"] for r in apigw.get_routes(ApiId=API_ID)["Items"]}
    integ_id = None
    for key in ("DELETE /results", "DELETE /results/{id}"):
        if key in routes:
            log(f"   {key} already exists")
            continue
        if not integ_id:
            integ_id = apigw.create_integration(ApiId=API_ID, IntegrationType="AWS_PROXY", IntegrationUri=fn_arn,
                                                PayloadFormatVersion="2.0", TimeoutInMillis=30000)["IntegrationId"]
        apigw.create_route(ApiId=API_ID, RouteKey=key, Target=f"integrations/{integ_id}")
        log(f"   created {key}")
    try:
        lam.add_permission(FunctionName=DELETE_FN, StatementId="apigw-invoke-delete", Action="lambda:InvokeFunction",
                           Principal="apigateway.amazonaws.com",
                           SourceArn=f"arn:aws:execute-api:{REGION}:{ACCOUNT}:{API_ID}/*/*/results*")
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceConflictException":
            raise


def update_cors():
    log("== 3/5 CORS")
    apigw.update_api(ApiId=API_ID, CorsConfiguration={
        "AllowOrigins": ["*"],  # set to your Amplify URL in production
        "AllowMethods": ["GET", "POST", "DELETE", "OPTIONS"],
        "AllowHeaders": ["content-type", "authorization", "x-filename", "x-user-id"],
        "MaxAge": 3600})
    log("   GET, POST, DELETE + Authorization header allowed")


def set_auth(on):
    log(f"== 4/5 {'Attaching' if on else 'REMOVING'} the Cognito authorizer on all routes")
    for r in apigw.get_routes(ApiId=API_ID)["Items"]:
        if r["RouteKey"].startswith("OPTIONS"):
            continue
        if on:
            apigw.update_route(ApiId=API_ID, RouteId=r["RouteId"], AuthorizationType="JWT", AuthorizerId=AUTH_ID)
        else:
            apigw.update_route(ApiId=API_ID, RouteId=r["RouteId"], AuthorizationType="NONE")
        log(f"   {r['RouteKey']:28s} -> {'JWT (login required)' if on else 'OPEN'}")


def call(method, path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(URL + path, method=method, headers=headers,
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raw = e.read() or b"{}"
        try:
            return e.code, json.loads(raw)
        except json.JSONDecodeError:
            return e.code, {"raw": raw.decode()[:200]}


def tests(email):
    log("== 5/5 Tests")
    time.sleep(5)
    code, _ = call("GET", "/results")
    log(f"   no token  GET /results        -> {code}  (expected 401)")
    code, _ = call("POST", "/analyze", {"cv_text": "x" * 40, "job_title": "Data Analyst"})
    log(f"   no token  POST /analyze       -> {code}  (expected 401)")
    if not email:
        log("   (add --email to also test the signed-in flow)")
        return
    pw = getpass.getpass(f"   Password for {email} (hidden): ")
    auth = idp.initiate_auth(ClientId=CLIENT_ID, AuthFlow="USER_PASSWORD_AUTH",
                             AuthParameters={"USERNAME": email, "PASSWORD": pw})["AuthenticationResult"]
    token = auth["IdToken"]
    log("   signed in (token not printed)")
    cv = ("Omar Hassan\nData Analyst\nSummary: Data Analyst with 2 years of experience. Skills: Python, SQL, "
          "Pandas, Excel, Power BI, Statistics, Git. Education: B.Sc. in Commerce, Cairo University.")
    code, up = call("POST", "/upload-cv", {"filename": "cv.txt", "file_base64": base64.b64encode(cv.encode()).decode(),
                                           "user_id": "someone-else"}, token)
    log(f"   POST /upload-cv               -> {code}  saved under user {up.get('user_id')} (ignored 'someone-else')")
    code, rep = call("POST", "/analyze", {"cv_text": cv, "job_title": "Machine Learning Engineer",
                                          "job_description": "Python, scikit-learn, SQL, Docker, AWS SageMaker",
                                          "user_id": "anonymous"}, token)
    aid = rep.get("analysis_id")
    log(f"   POST /analyze                 -> {code}  match {rep.get('match', {}).get('match_score')}% "
        f"| saved for {rep.get('user_id')}")
    code, one = call("GET", f"/results/{aid}", token=token)
    log(f"   GET /results/{{id}}             -> {code}")
    code, hist = call("GET", "/results?user_id=anonymous", token=token)
    owners = {x.get("user_id") for x in hist.get("results", [])}
    log(f"   GET /results?user_id=anonymous -> {code}  returned {hist.get('count')} item(s), owners {owners} "
        f"(only YOUR id = safe)")
    code, cl = call("POST", "/copilot/interview", rep.get("copilot_input"), token)
    log(f"   POST /copilot/interview       -> {code}  {len(cl.get('questions', []))} questions")
    code, d = call("DELETE", f"/results/{aid}", token=token)
    log(f"   DELETE /results/{{id}}          -> {code}  {d}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", help="test user e-mail (password asked, hidden)")
    ap.add_argument("--rollback", action="store_true", help="remove the authorizer (API open again)")
    a = ap.parse_args()
    log(f"Account {ACCOUNT} | API {API_ID} | authorizer {AUTH_ID}")
    if a.rollback:
        set_auth(False)
        log("\nAPI is OPEN again.")
    else:
        update_lambdas()
        add_delete_routes()
        update_cors()
        set_auth(True)
        tests(a.email)
        log("\nDONE. The API now requires a Cognito login token:  Authorization: Bearer <IdToken>")
