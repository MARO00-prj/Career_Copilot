"""
Career Copilot - deploy POST /upload-cv (CV file -> private S3 -> text).

Creates / updates:
  - S3 bucket  career-copilot-cv-uploads-<account>  (private, encrypted, HTTPS-only, auto-delete after 30 days)
  - Lambda Layer career-copilot-docparse  (pypdf + python-docx, built for Lambda Linux / Python 3.12)
  - IAM role  career-copilot-upload-role  (logs + this bucket + Textract)
  - Lambda    career-copilot-upload-cv
  - Route     POST /upload-cv  on the existing HTTP API  career-copilot-api
Then tests a text PDF, a DOCX, a scanned PDF (Textract) and passes the text to /analyze.

Folder layout:
    backend/
      deploy_upload_cv.py   upload_cv_lambda.py   test_files/*.pdf *.docx

Run in AWS CloudShell (us-east-1):   python3 deploy_upload_cv.py
"""
import base64
import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

REGION = "us-east-1"
HERE = Path(__file__).parent
FN = "career-copilot-upload-cv"
ROLE = "career-copilot-upload-role"
LAYER = "career-copilot-docparse"
API_NAME = "career-copilot-api"
RETENTION_DAYS = 30

s = boto3.Session(region_name=REGION)
iam, lam, apigw, s3, sts = (s.client(x) for x in ("iam", "lambda", "apigatewayv2", "s3", "sts"))
ACCOUNT = sts.get_caller_identity()["Account"]
BUCKET = f"career-copilot-cv-uploads-{ACCOUNT}"


def log(m):
    print(m, flush=True)


def ensure_bucket():
    log("== 1/6 Private uploads bucket")
    try:
        s3.head_bucket(Bucket=BUCKET)
    except ClientError:
        s3.create_bucket(Bucket=BUCKET)
    s3.put_public_access_block(Bucket=BUCKET, PublicAccessBlockConfiguration={
        "BlockPublicAcls": True, "IgnorePublicAcls": True, "BlockPublicPolicy": True, "RestrictPublicBuckets": True})
    s3.put_bucket_encryption(Bucket=BUCKET, ServerSideEncryptionConfiguration={
        "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]})
    s3.put_bucket_lifecycle_configuration(Bucket=BUCKET, LifecycleConfiguration={"Rules": [{
        "ID": "delete-cvs-after-30-days", "Status": "Enabled", "Filter": {"Prefix": "uploads/"},
        "Expiration": {"Days": RETENTION_DAYS}}]})
    s3.put_bucket_policy(Bucket=BUCKET, Policy=json.dumps({"Version": "2012-10-17", "Statement": [{
        "Sid": "DenyInsecureTransport", "Effect": "Deny", "Principal": "*", "Action": "s3:*",
        "Resource": [f"arn:aws:s3:::{BUCKET}", f"arn:aws:s3:::{BUCKET}/*"],
        "Condition": {"Bool": {"aws:SecureTransport": "false"}}}]}))
    log(f"   s3://{BUCKET}  (private, AES256, HTTPS-only, files deleted after {RETENTION_DAYS} days)")


def build_layer():
    log("== 2/6 Lambda Layer (pypdf + python-docx for Python 3.12 / x86_64)")
    tmp = Path(tempfile.mkdtemp())
    target = tmp / "python"
    cmd = [sys.executable, "-m", "pip", "install", "--quiet", "--no-cache-dir",
           "--platform", "manylinux2014_x86_64", "--implementation", "cp", "--python-version", "3.12",
           "--only-binary=:all:", "--target", str(target), "pypdf>=4", "python-docx>=1.1"]
    subprocess.run(cmd, check=True)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in target.rglob("*"):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, f.relative_to(tmp))
    shutil.rmtree(tmp)
    v = lam.publish_layer_version(LayerName=LAYER, Description="pypdf + python-docx (Career Copilot CV upload)",
                                  Content={"ZipFile": buf.getvalue()}, CompatibleRuntimes=["python3.12"],
                                  CompatibleArchitectures=["x86_64"])
    log(f"   layer {LAYER}:{v['Version']}  ({len(buf.getvalue()) / 1e6:.1f} MB)")
    return v["LayerVersionArn"]


def ensure_role():
    log("== 3/6 IAM role")
    trust = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow",
             "Principal": {"Service": "lambda.amazonaws.com"}, "Action": "sts:AssumeRole"}]}
    policy = {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": ["s3:PutObject", "s3:GetObject"], "Resource": f"arn:aws:s3:::{BUCKET}/uploads/*"},
        {"Effect": "Allow", "Action": ["textract:DetectDocumentText", "textract:StartDocumentTextDetection",
                                        "textract:GetDocumentTextDetection"], "Resource": "*"}]}
    new = False
    try:
        role = iam.get_role(RoleName=ROLE)
    except ClientError:
        role = iam.create_role(RoleName=ROLE, AssumeRolePolicyDocument=json.dumps(trust))
        iam.attach_role_policy(RoleName=ROLE,
                               PolicyArn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole")
        new = True
    iam.put_role_policy(RoleName=ROLE, PolicyName="upload-cv-access", PolicyDocument=json.dumps(policy))
    if new:
        log("   waiting 15s for the new role...")
        time.sleep(15)
    return role["Role"]["Arn"]


def ensure_lambda(role_arn, layer_arn):
    log("== 4/6 Lambda function")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(HERE / "upload_cv_lambda.py", "lambda_function.py")
    code = buf.getvalue()
    cfg = dict(Timeout=60, MemorySize=512, Layers=[layer_arn],
               Environment={"Variables": {"UPLOAD_BUCKET": BUCKET, "MAX_BYTES": str(4 * 1024 * 1024)}})
    try:
        lam.get_function(FunctionName=FN)
        lam.update_function_code(FunctionName=FN, ZipFile=code)
        lam.get_waiter("function_updated_v2").wait(FunctionName=FN)
        lam.update_function_configuration(FunctionName=FN, **cfg)
        log(f"   updated {FN}")
    except ClientError:
        lam.create_function(FunctionName=FN, Runtime="python3.12", Role=role_arn,
                            Handler="lambda_function.lambda_handler", Code={"ZipFile": code},
                            Description="Career Copilot /upload-cv: CV file -> S3 -> text", **cfg)
        log(f"   created {FN}")
    lam.get_waiter("function_active_v2").wait(FunctionName=FN)
    lam.get_waiter("function_updated_v2").wait(FunctionName=FN)
    return lam.get_function(FunctionName=FN)["Configuration"]["FunctionArn"]


def ensure_route(fn_arn):
    log("== 5/6 API route POST /upload-cv")
    api = next((a for a in apigw.get_apis()["Items"] if a["Name"] == API_NAME), None)
    if not api:
        raise SystemExit(f"API '{API_NAME}' not found")
    api_id = api["ApiId"]
    if not any(r["RouteKey"] == "POST /upload-cv" for r in apigw.get_routes(ApiId=api_id)["Items"]):
        integ = apigw.create_integration(ApiId=api_id, IntegrationType="AWS_PROXY", IntegrationUri=fn_arn,
                                         PayloadFormatVersion="2.0", TimeoutInMillis=30000)
        apigw.create_route(ApiId=api_id, RouteKey="POST /upload-cv", Target=f"integrations/{integ['IntegrationId']}")
        log("   route created")
    else:
        log("   route already exists")
    try:
        lam.add_permission(FunctionName=FN, StatementId="apigw-invoke-upload", Action="lambda:InvokeFunction",
                           Principal="apigateway.amazonaws.com",
                           SourceArn=f"arn:aws:execute-api:{REGION}:{ACCOUNT}:{api_id}/*/*/upload-cv")
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceConflictException":
            raise
    return f"https://{api_id}.execute-api.{REGION}.amazonaws.com"


def post(url, body, timeout=45):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"},
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test(url):
    log("== 6/6 Tests")
    time.sleep(5)
    files = HERE / "test_files"
    last_text = None
    for name in ["sample_cv.pdf", "sample_cv.docx", "scanned_cv.pdf"]:
        p = files / name
        if not p.exists():
            continue
        body = {"filename": name, "content_base64": base64.b64encode(p.read_bytes()).decode()}
        for attempt in range(2):
            code, out = post(url + "/upload-cv", body)
            if code != 404:
                break
            time.sleep(5)
        if code == 200:
            last_text = last_text or out["text"]
            log(f"   {name:16s} HTTP 200 | {out['method']:11s} | {out['word_count']} words | "
                f"{out['text'][:60].replace(chr(10), ' / ')}... {out['warnings'] or ''}")
        else:
            log(f"   {name:16s} HTTP {code} | {out}")
    code, out = post(url + "/upload-cv", {"filename": "virus.exe", "content_base64": base64.b64encode(b"MZ...").decode()})
    log(f"   virus.exe        HTTP {code} | {out.get('error')}  (expected 415)")

    if last_text:
        log("   -> passing the uploaded CV text to POST /analyze ...")
        code, out = post(url + "/analyze", {"cv_text": last_text, "job_title": "Machine Learning Engineer",
                                            "job_description": "Python, scikit-learn, SQL, Docker, AWS SageMaker, MLOps"})
        if code == 200:
            log(f"   /analyze HTTP 200 | match {out['match']['match_score']}% | "
                f"salary EGP {out['salary']['salary_min']:,}-{out['salary']['salary_max']:,}")
        else:
            log(f"   /analyze HTTP {code} | {out}")


if __name__ == "__main__":
    log(f"Account {ACCOUNT} | region {REGION}")
    ensure_bucket()
    layer_arn = build_layer()
    role_arn = ensure_role()
    fn_arn = ensure_lambda(role_arn, layer_arn)
    url = ensure_route(fn_arn)
    test(url)
    log(f"\nDONE.  POST {url}/upload-cv")
