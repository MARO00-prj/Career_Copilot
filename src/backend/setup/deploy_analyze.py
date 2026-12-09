"""
Career Copilot - deploy the /analyze Lambda and add it to the existing HTTP API.

Folder layout:
    backend/
      deploy_analyze.py      <- this file
      analyze_lambda.py
      skills_taxonomy.json

Run in AWS CloudShell (us-east-1), AFTER the SageMaker endpoints are InService:
    python3 deploy_analyze.py
"""
import io
import json
import time
import urllib.request
import zipfile
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

REGION = "us-east-1"
HERE = Path(__file__).parent
FN = "career-copilot-analyze"
ROLE = "career-copilot-analyze-role"
API_NAME = "career-copilot-api"
ENDPOINTS = ["career-copilot-cv-parser", "career-copilot-salary"]

s = boto3.Session(region_name=REGION)
iam, lam, apigw, sts = s.client("iam"), s.client("lambda"), s.client("apigatewayv2"), s.client("sts")
ACCOUNT = sts.get_caller_identity()["Account"]


def log(m):
    print(m, flush=True)


def ensure_role():
    log("== 1/4 IAM role")
    trust = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow",
             "Principal": {"Service": "lambda.amazonaws.com"}, "Action": "sts:AssumeRole"}]}
    policy = {"Version": "2012-10-17", "Statement": [{
        "Effect": "Allow", "Action": "sagemaker:InvokeEndpoint",
        "Resource": [f"arn:aws:sagemaker:{REGION}:{ACCOUNT}:endpoint/{e}" for e in ENDPOINTS]}]}
    new = False
    try:
        role = iam.get_role(RoleName=ROLE)
    except ClientError:
        role = iam.create_role(RoleName=ROLE, AssumeRolePolicyDocument=json.dumps(trust))
        iam.attach_role_policy(RoleName=ROLE,
                               PolicyArn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole")
        new = True
    iam.put_role_policy(RoleName=ROLE, PolicyName="invoke-sagemaker-endpoints", PolicyDocument=json.dumps(policy))
    if new:
        log("   waiting 15s for the new role...")
        time.sleep(15)
    return role["Role"]["Arn"]


def build_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(HERE / "analyze_lambda.py", "lambda_function.py")
        z.write(HERE / "skills_taxonomy.json", "skills_taxonomy.json")
    return buf.getvalue()


def ensure_lambda(role_arn):
    log("== 2/4 Lambda function")
    code = build_zip()
    env = {"Variables": {"CV_ENDPOINT": ENDPOINTS[0], "SALARY_ENDPOINT": ENDPOINTS[1]}}
    try:
        lam.get_function(FunctionName=FN)
        lam.update_function_code(FunctionName=FN, ZipFile=code)
        lam.get_waiter("function_updated_v2").wait(FunctionName=FN)
        lam.update_function_configuration(FunctionName=FN, Environment=env, Timeout=60, MemorySize=256)
        log(f"   updated {FN}")
    except ClientError:
        lam.create_function(FunctionName=FN, Runtime="python3.12", Role=role_arn,
                            Handler="lambda_function.lambda_handler", Code={"ZipFile": code},
                            Timeout=60, MemorySize=256, Environment=env,
                            Description="Career Copilot /analyze: CV parser + match score + salary")
        log(f"   created {FN}")
    lam.get_waiter("function_active_v2").wait(FunctionName=FN)
    lam.get_waiter("function_updated_v2").wait(FunctionName=FN)
    return lam.get_function(FunctionName=FN)["Configuration"]["FunctionArn"]


def ensure_route(fn_arn):
    log("== 3/4 API Gateway route POST /analyze")
    api = next((a for a in apigw.get_apis()["Items"] if a["Name"] == API_NAME), None)
    if not api:
        raise SystemExit(f"API '{API_NAME}' not found - run deploy_copilot.sh first.")
    api_id = api["ApiId"]
    routes = apigw.get_routes(ApiId=api_id)["Items"]
    if not any(r["RouteKey"] == "POST /analyze" for r in routes):
        integ = apigw.create_integration(ApiId=api_id, IntegrationType="AWS_PROXY", IntegrationUri=fn_arn,
                                         PayloadFormatVersion="2.0", TimeoutInMillis=30000)
        apigw.create_route(ApiId=api_id, RouteKey="POST /analyze", Target=f"integrations/{integ['IntegrationId']}")
        log("   route created")
    else:
        log("   route already exists")
    try:
        lam.add_permission(FunctionName=FN, StatementId="apigw-invoke-analyze", Action="lambda:InvokeFunction",
                           Principal="apigateway.amazonaws.com",
                           SourceArn=f"arn:aws:execute-api:{REGION}:{ACCOUNT}:{api_id}/*/*/analyze")
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceConflictException":
            raise
    return f"https://{api_id}.execute-api.{REGION}.amazonaws.com"


def test(url):
    log("== 4/4 End-to-end test (first call can take ~10-20s while serverless endpoints wake up)")
    body = {
        "cv_text": "Omar Hassan\nData Analyst Summary: Data Analyst with 2 years of experience. "
                   "Skills: Python, SQL, Excel, Power BI, Pandas, Statistics. B.Sc. in Commerce, Cairo University.",
        "job_title": "Machine Learning Engineer",
        "job_description": "We need a Machine Learning Engineer: Python, scikit-learn, SQL, Docker, "
                           "AWS SageMaker, MLOps, Git.",
    }
    for attempt in range(3):
        req = urllib.request.Request(url + "/analyze", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=40) as r:
                out = json.loads(r.read())
            log(f"   HTTP 200 in {time.time() - t0:.1f}s")
            m, sal, cur = out["match"], out["salary"], out["salary_current_profile"]
            log(f"   CV       : {out['cv']['canonical_job_title']} | {out['cv']['years_of_experience']} yrs | "
                f"{len(out['cv']['skills'])} skills")
            log(f"   Match    : {m['match_score']}% ({m['label']}) | matched {m['matched_skills']} | gaps {m['skill_gaps']}")
            log(f"   Salary   : target job EGP {sal['salary_min']:,} / {sal['salary_typical']:,} / {sal['salary_max']:,}"
                f" ({sal['inputs_used']['title']}, {sal['inputs_used']['level']})")
            log(f"   Current  : EGP {cur['salary_typical']:,} as {cur['title']}")
            return
        except urllib.error.HTTPError as e:
            log(f"   HTTP {e.code}: {e.read().decode()[:300]}")
        except Exception as e:  # noqa: BLE001
            log(f"   attempt {attempt + 1}: {e}")
        time.sleep(10)


if __name__ == "__main__":
    log(f"Account {ACCOUNT} | region {REGION}")
    role_arn = ensure_role()
    fn_arn = ensure_lambda(role_arn)
    url = ensure_route(fn_arn)
    test(url)
    log(f"\nDONE.  POST {url}/analyze")
