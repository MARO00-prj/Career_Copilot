"""
Step 6 - Package Salary Predictor for SageMaker, add requirements.txt to both
model packages, test SageMaker inference locally, and generate deploy_sagemaker.py.

Reads  : models/salary_model.pkl
         models/cv_parser/  (from step4_cv_parser.py)
Saves  : models/salary_predictor/inference.py
         models/salary_predictor/requirements.txt
         models/salary_predictor_model.tar.gz   (SageMaker-ready)
         models/cv_parser_model.tar.gz          (re-packed with code/requirements.txt)
         deploy_sagemaker.py                    (one-command AWS upload & deploy)
"""
import importlib.util
import json
import shutil
import tarfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MODEL_DIR = BASE_DIR / "models"
SALARY_PKL = MODEL_DIR / "salary_model.pkl"
SALARY_PKG_DIR = MODEL_DIR / "salary_predictor"
SALARY_TAR = MODEL_DIR / "salary_predictor_model.tar.gz"

CV_DIR = MODEL_DIR / "cv_parser"
CV_TAR = MODEL_DIR / "cv_parser_model.tar.gz"

SALARY_PKG_DIR.mkdir(parents=True, exist_ok=True)

# =========================
# 1. SALARY PREDICTOR SAGEMAKER INFERENCE HANDLER
# =========================
SALARY_INFERENCE_CODE = '''"""SageMaker real-time inference handler for Career Copilot Salary Predictor (XGBoost)."""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

CAT_COLS = ["job_title", "experience_level", "company_size", "location", "work_arrangement"]


def model_fn(model_dir):
    return joblib.load(Path(model_dir) / "salary_model.pkl")


def input_fn(request_body, request_content_type="application/json"):
    if request_content_type == "application/json":
        return json.loads(request_body)
    raise ValueError(f"Unsupported content type: {request_content_type}")


def predict_fn(payload, bundle):
    years = float(payload.get("years_of_experience", 1.5))
    exp_level = payload.get("experience_level")
    if not exp_level:
        exp_level = "Junior" if years < 2.5 else ("Mid" if years < 5.0 else "Senior")

    row = {
        "job_title": str(payload.get("job_title", "Data Analyst")),
        "experience_level": str(exp_level),
        "years_of_experience": years,
        "company_size": str(payload.get("company_size", "Medium")),
        "location": str(payload.get("location", "Cairo")),
        "work_arrangement": str(payload.get("work_arrangement", "Hybrid")),
    }
    skills = set(payload.get("skills", []))

    X = pd.DataFrame(0, index=[0], columns=bundle["feature_columns"])
    if "years_of_experience" in X.columns:
        X["years_of_experience"] = years

    for c in CAT_COLS:
        col = f"{c}={row[c]}"
        if col in X.columns:
            X[col] = 1

    if bundle.get("use_skills", False):
        for s in bundle.get("skill_columns", []):
            if s in X.columns:
                X[s] = int(s in skills)

    raw_pred = float(bundle["model"].predict(X)[0])
    avg = float(np.exp(raw_pred)) if bundle.get("target_is_log", True) else raw_pred

    round_500 = lambda v: int(round(v / 500.0) * 500)
    return {
        "salary_min": round_500(avg * bundle["min_ratio"]),
        "salary_avg": round_500(avg),
        "salary_max": round_500(avg * bundle["max_ratio"]),
        "currency": "EGP",
        "period": "monthly",
        "inputs_used": row,
    }


def output_fn(prediction, response_content_type="application/json"):
    return json.dumps(prediction, ensure_ascii=False)
'''

SALARY_REQUIREMENTS = "xgboost>=2.0.0\njoblib>=1.3.0\npandas>=2.0.0\nnumpy>=1.24.0\n"
CV_REQUIREMENTS = "spacy>=3.7.0\n"

# =========================
# 2. AWS DEPLOYMENT SCRIPT (RUN ONCE AWS BUCKET & ROLE ARE READY)
# =========================
DEPLOY_SCRIPT = '''"""
Deploy Career Copilot datasets & ML endpoints to AWS (S3 + SageMaker).

Prerequisites:
  1. pip install boto3 sagemaker
  2. Configure AWS credentials:  aws configure
  3. Set environment variables (get these from the Cloud team: Ahmed, Adam, Basmalla):
       set S3_BUCKET=your-career-copilot-bucket
       set SAGEMAKER_ROLE_ARN=arn:aws:iam::ACCOUNT_ID:role/YourSageMakerRole
       set AWS_REGION=us-east-1
  4. Run:  python deploy_sagemaker.py
"""
import os
from pathlib import Path

import boto3
import sagemaker
from sagemaker.sklearn.model import SKLearnModel

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data" / "processed"
MODEL_DIR = BASE_DIR / "models"

S3_BUCKET = os.environ.get("S3_BUCKET", "")
ROLE_ARN = os.environ.get("SAGEMAKER_ROLE_ARN", "")
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
INSTANCE_TYPE = os.environ.get("SAGEMAKER_INSTANCE_TYPE", "ml.t2.medium")

if not S3_BUCKET or not ROLE_ARN:
    raise SystemExit(
        "Missing S3_BUCKET or SAGEMAKER_ROLE_ARN environment variables.\\n"
        "Set them first, e.g. in PowerShell:\\n"
        '  $env:S3_BUCKET="career-copilot-bucket"\\n'
        '  $env:SAGEMAKER_ROLE_ARN="arn:aws:iam::123456789012:role/SageMakerExecRole"\\n'
        "Then run: python deploy_sagemaker.py"
    )

s3 = boto3.client("s3", region_name=AWS_REGION)
session = sagemaker.Session(boto3.Session(region_name=AWS_REGION))


def upload_file(local_path: Path, s3_key: str) -> str:
    print(f"  Uploading {local_path.name} -> s3://{S3_BUCKET}/{s3_key}")
    s3.upload_file(str(local_path), S3_BUCKET, s3_key)
    return f"s3://{S3_BUCKET}/{s3_key}"


def main():
    print("[1/3] Uploading processed datasets to S3 (completes Step 1.1)...")
    for p in sorted(DATA_DIR.glob("*")):
        if p.is_file():
            upload_file(p, f"datasets/processed/{p.name}")

    print("\\n[2/3] Uploading model packages to S3...")
    cv_s3_uri = upload_file(MODEL_DIR / "cv_parser_model.tar.gz", "models/cv_parser_model.tar.gz")
    sal_s3_uri = upload_file(MODEL_DIR / "salary_predictor_model.tar.gz", "models/salary_predictor_model.tar.gz")

    print(f"\\n[3/3] Deploying real-time SageMaker endpoints on {INSTANCE_TYPE}...")
    cv_model = SKLearnModel(
        model_data=cv_s3_uri,
        role=ROLE_ARN,
        entry_point="inference.py",
        framework_version="1.2-1",
        py_version="py3",
        sagemaker_session=session,
    )
    cv_model.deploy(
        initial_instance_count=1,
        instance_type=INSTANCE_TYPE,
        endpoint_name="career-copilot-cv-parser",
    )
    print("  -> Deployed endpoint: career-copilot-cv-parser")

    sal_model = SKLearnModel(
        model_data=sal_s3_uri,
        role=ROLE_ARN,
        entry_point="inference.py",
        framework_version="1.2-1",
        py_version="py3",
        sagemaker_session=session,
    )
    sal_model.deploy(
        initial_instance_count=1,
        instance_type=INSTANCE_TYPE,
        endpoint_name="career-copilot-salary-predictor",
    )
    print("  -> Deployed endpoint: career-copilot-salary-predictor")
    print("\\nAll SageMaker endpoints are LIVE!")


if __name__ == "__main__":
    main()
'''


def main():
    print("=" * 70)
    print("CAREER COPILOT - STEP 6 SAGEMAKER PACKAGING & LOCAL VERIFICATION")
    print("=" * 70)

    if not SALARY_PKL.exists():
        raise FileNotFoundError(
            f"Missing {SALARY_PKL}. Run `python step3_train_salary_model.py` first!"
        )

    # 1. Package Salary Predictor
    shutil.copy(SALARY_PKL, SALARY_PKG_DIR / "salary_model.pkl")
    (SALARY_PKG_DIR / "inference.py").write_text(SALARY_INFERENCE_CODE, encoding="utf-8")
    (SALARY_PKG_DIR / "requirements.txt").write_text(SALARY_REQUIREMENTS, encoding="utf-8")

    with tarfile.open(SALARY_TAR, "w:gz") as tar:
        tar.add(SALARY_PKG_DIR / "salary_model.pkl", arcname="salary_model.pkl")
        tar.add(SALARY_PKG_DIR / "inference.py", arcname="code/inference.py")
        tar.add(SALARY_PKG_DIR / "requirements.txt", arcname="code/requirements.txt")

    print(f"\n[1] Packaged Salary Predictor -> {SALARY_TAR} ({SALARY_TAR.stat().st_size / 1024:.1f} KB)")

    # 2. Repack CV Parser with code/requirements.txt so SageMaker auto-installs spaCy
    if (CV_DIR / "spacy_ner").exists() and (CV_DIR / "inference.py").exists():
        (CV_DIR / "requirements.txt").write_text(CV_REQUIREMENTS, encoding="utf-8")
        with tarfile.open(CV_TAR, "w:gz") as tar:
            tar.add(CV_DIR / "spacy_ner", arcname="spacy_ner")
            tar.add(CV_DIR / "skills_taxonomy.json", arcname="skills_taxonomy.json")
            tar.add(CV_DIR / "inference.py", arcname="code/inference.py")
            tar.add(CV_DIR / "requirements.txt", arcname="code/requirements.txt")
        print(f"[2] Re-packaged CV Parser (+requirements.txt) -> {CV_TAR} ({CV_TAR.stat().st_size / (1024*1024):.2f} MB)")
    else:
        print("[2] WARNING: models/cv_parser not found; skipped CV Parser repack.")

    # 3. Local SageMaker handler verification for Salary Predictor
    print("\n[3] Verifying Salary Predictor SageMaker inference handler locally...")
    spec = importlib.util.spec_from_file_location("salary_inf", SALARY_PKG_DIR / "inference.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    bundle = mod.model_fn(SALARY_PKG_DIR)
    sample_requests = [
        {"job_title": "AI Engineer", "years_of_experience": 2.5, "location": "Cairo", "work_arrangement": "Hybrid", "company_size": "Large"},
        {"job_title": "Data Analyst", "years_of_experience": 1.5, "location": "Alexandria", "work_arrangement": "On-site", "company_size": "Medium"},
        {"job_title": "MLOps Engineer", "years_of_experience": 6.5, "location": "Remote", "work_arrangement": "Remote", "company_size": "Startup"},
    ]
    for req in sample_requests:
        inp = mod.input_fn(json.dumps(req), "application/json")
        pred = mod.predict_fn(inp, bundle)
        out = mod.output_fn(pred, "application/json")
        print(f"  -> {req['job_title']} ({req['years_of_experience']} yrs, {req['location']}): {out}")

    # 4. Write deploy_sagemaker.py
    deploy_path = BASE_DIR / "deploy_sagemaker.py"
    deploy_path.write_text(DEPLOY_SCRIPT, encoding="utf-8")
    print(f"\n[4] Generated AWS deployment script -> {deploy_path}")
    print("\nStep 6 Complete! Both model packages are ready for SageMaker.")


if __name__ == "__main__":
    main()