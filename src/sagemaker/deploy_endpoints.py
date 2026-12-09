"""
Career Copilot - deploy the two SageMaker endpoints (Salary Predictor + CV Parser).

Folder layout (keep it like this):
    sagemaker/
      deploy_endpoints.py          <- this file
      salary/inference.py, salary/salary_model.json
      cv_parser/inference.py, cv_parser/skills_taxonomy.json

Run in AWS CloudShell (region us-east-1):
    python3 deploy_endpoints.py                    # SERVERLESS endpoints (default, pay per request)
    python3 deploy_endpoints.py --mode realtime    # real-time ml.t2.medium + auto-scaling  (~$0.06/hour EACH, 24/7!)
    python3 deploy_endpoints.py --test             # only test the existing endpoints
    python3 deploy_endpoints.py --delete           # delete both endpoints (stop all costs)

Serverless endpoints scale automatically (0 -> MaxConcurrency) and cost nothing when idle,
so they fit a student budget. Real-time endpoints are always on and are billed every hour.
"""
import argparse
import io
import json
import tarfile
import time
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

REGION = "us-east-1"
HERE = Path(__file__).parent
ROLE_NAME = "career-copilot-sagemaker-role"
# AWS-managed scikit-learn inference container (our code only needs Python + numpy)
DEFAULT_IMAGE = "683313688378.dkr.ecr.us-east-1.amazonaws.com/sagemaker-scikit-learn:1.2-1-cpu-py3"

ENDPOINTS = {
    "salary": {
        "endpoint": "career-copilot-salary",
        "folder": HERE / "salary",
        "files": ["salary_model.json"],
        "sample": {"title": "Machine Learning Engineer", "level": "Mid", "years": 3, "languages": ["Python", "SQL"]},
    },
    "cv_parser": {
        "endpoint": "career-copilot-cv-parser",
        "folder": HERE / "cv_parser",
        "files": ["skills_taxonomy.json"],
        "sample": {"cv_text": "Machine Learning Engineer with 3+ years of experience. Skills: Python, SQL, "
                           "scikit-learn, Docker, AWS. B.Sc. in Computer Engineering, Cairo University."},
    },
}

s = boto3.Session(region_name=REGION)
sts, s3, iam = s.client("sts"), s.client("s3"), s.client("iam")
sm, smr, aas = s.client("sagemaker"), s.client("sagemaker-runtime"), s.client("application-autoscaling")
ACCOUNT = sts.get_caller_identity()["Account"]
BUCKET = f"career-copilot-models-{ACCOUNT}"


def log(msg):
    print(msg, flush=True)


# ---------------------------------------------------------------- setup
def ensure_bucket():
    try:
        s3.head_bucket(Bucket=BUCKET)
    except ClientError:
        s3.create_bucket(Bucket=BUCKET)
    s3.put_public_access_block(Bucket=BUCKET, PublicAccessBlockConfiguration={
        "BlockPublicAcls": True, "IgnorePublicAcls": True, "BlockPublicPolicy": True, "RestrictPublicBuckets": True})
    log(f"   bucket: s3://{BUCKET} (private)")


def ensure_role():
    trust = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow",
             "Principal": {"Service": "sagemaker.amazonaws.com"}, "Action": "sts:AssumeRole"}]}
    policy = {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": ["s3:GetObject", "s3:ListBucket"],
         "Resource": [f"arn:aws:s3:::{BUCKET}", f"arn:aws:s3:::{BUCKET}/*"]},
        {"Effect": "Allow", "Action": ["ecr:GetAuthorizationToken", "ecr:BatchGetImage",
                                        "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"], "Resource": "*"},
        {"Effect": "Allow", "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents",
                                        "logs:DescribeLogStreams", "cloudwatch:PutMetricData"], "Resource": "*"},
    ]}
    new = False
    try:
        role = iam.get_role(RoleName=ROLE_NAME)
    except ClientError:
        role = iam.create_role(RoleName=ROLE_NAME, AssumeRolePolicyDocument=json.dumps(trust))
        new = True
    iam.put_role_policy(RoleName=ROLE_NAME, PolicyName="career-copilot-sagemaker", PolicyDocument=json.dumps(policy))
    if new:
        log("   waiting 15s for the new role to propagate...")
        time.sleep(15)
    log(f"   role: {ROLE_NAME}")
    return role["Role"]["Arn"]


def package(cfg, name, version):
    """model.tar.gz = model files at the root + code/inference.py"""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for f in cfg["files"]:
            tar.add(cfg["folder"] / f, arcname=f)
        tar.add(cfg["folder"] / "inference.py", arcname="code/inference.py")
    key = f"models/{name}/{version}/model.tar.gz"
    s3.put_object(Bucket=BUCKET, Key=key, Body=buf.getvalue())
    log(f"   uploaded s3://{BUCKET}/{key} ({len(buf.getvalue()) / 1024:.1f} KB)")
    return f"s3://{BUCKET}/{key}"


# ---------------------------------------------------------------- deploy
def endpoint_exists(ep):
    try:
        return sm.describe_endpoint(EndpointName=ep)["EndpointStatus"]
    except ClientError:
        return None


def deploy(name, cfg, role_arn, image, mode):
    ep = cfg["endpoint"]
    version = time.strftime("%Y%m%d-%H%M%S")
    log(f"\n== Deploying {name} -> endpoint '{ep}' ({mode})")
    data_url = package(cfg, name, version)

    model_name = f"{ep}-{version}"
    sm.create_model(
        ModelName=model_name,
        ExecutionRoleArn=role_arn,
        PrimaryContainer={
            "Image": image,
            "ModelDataUrl": data_url,
            "Environment": {"SAGEMAKER_PROGRAM": "inference.py",
                            "SAGEMAKER_SUBMIT_DIRECTORY": "/opt/ml/model/code",
                            "SAGEMAKER_CONTAINER_LOG_LEVEL": "20"},
        },
    )
    variant = {"VariantName": "AllTraffic", "ModelName": model_name}
    if mode == "serverless":
        variant["ServerlessConfig"] = {"MemorySizeInMB": 2048, "MaxConcurrency": 2}
    else:
        variant.update({"InstanceType": "ml.t2.medium", "InitialInstanceCount": 1})
    config_name = f"{ep}-cfg-{version}"
    sm.create_endpoint_config(EndpointConfigName=config_name, ProductionVariants=[variant])

    if endpoint_exists(ep):
        sm.update_endpoint(EndpointName=ep, EndpointConfigName=config_name)
        log("   updating existing endpoint...")
    else:
        sm.create_endpoint(EndpointName=ep, EndpointConfigName=config_name)
        log("   creating endpoint (usually 3-8 minutes)...")
    sm.get_waiter("endpoint_in_service").wait(EndpointName=ep, WaiterConfig={"Delay": 20, "MaxAttempts": 60})
    log(f"   {ep} is InService")

    if mode == "realtime":
        set_autoscaling(ep)


def set_autoscaling(ep):
    """Target tracking on invocations per instance: scale 1 -> 2 instances."""
    resource_id = f"endpoint/{ep}/variant/AllTraffic"
    aas.register_scalable_target(ServiceNamespace="sagemaker", ResourceId=resource_id,
                                 ScalableDimension="sagemaker:variant:DesiredInstanceCount",
                                 MinCapacity=1, MaxCapacity=2)
    aas.put_scaling_policy(
        PolicyName=f"{ep}-invocations", ServiceNamespace="sagemaker", ResourceId=resource_id,
        ScalableDimension="sagemaker:variant:DesiredInstanceCount", PolicyType="TargetTrackingScaling",
        TargetTrackingScalingPolicyConfiguration={
            "TargetValue": 100.0,  # invocations per instance per minute
            "PredefinedMetricSpecification": {"PredefinedMetricType": "SageMakerVariantInvocationsPerInstance"},
            "ScaleInCooldown": 300, "ScaleOutCooldown": 60,
        },
    )
    log("   auto-scaling: 1-2 instances, target 100 invocations/instance/minute")


# ---------------------------------------------------------------- test / delete
def test(name, cfg):
    ep = cfg["endpoint"]
    t0 = time.time()
    resp = smr.invoke_endpoint(EndpointName=ep, ContentType="application/json", Accept="application/json",
                               Body=json.dumps(cfg["sample"]))
    out = json.loads(resp["Body"].read())
    log(f"\n== Test {ep}  ({time.time() - t0:.1f}s)")
    log("   request : " + json.dumps(cfg["sample"])[:200])
    log("   response: " + json.dumps(out)[:600])


def delete(cfg):
    ep = cfg["endpoint"]
    if not endpoint_exists(ep):
        log(f"   {ep}: not found")
        return
    try:
        aas.deregister_scalable_target(ServiceNamespace="sagemaker", ResourceId=f"endpoint/{ep}/variant/AllTraffic",
                                       ScalableDimension="sagemaker:variant:DesiredInstanceCount")
    except ClientError:
        pass
    config_name = sm.describe_endpoint(EndpointName=ep)["EndpointConfigName"]
    sm.delete_endpoint(EndpointName=ep)
    sm.delete_endpoint_config(EndpointConfigName=config_name)
    log(f"   deleted {ep}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["serverless", "realtime"], default="serverless")
    ap.add_argument("--only", choices=list(ENDPOINTS), help="deploy just one of them")
    ap.add_argument("--image", default=DEFAULT_IMAGE, help="SageMaker scikit-learn inference image URI")
    ap.add_argument("--test", action="store_true", help="only test existing endpoints")
    ap.add_argument("--delete", action="store_true", help="delete the endpoints")
    a = ap.parse_args()
    targets = {a.only: ENDPOINTS[a.only]} if a.only else ENDPOINTS
    log(f"Account {ACCOUNT} | region {REGION}")

    if a.delete:
        for cfg in targets.values():
            delete(cfg)
        return
    if not a.test:
        log("\n== Setup")
        ensure_bucket()
        role_arn = ensure_role()
        if a.mode == "realtime":
            log("   !! real-time endpoints are billed every hour until you run --delete")
        for name, cfg in targets.items():
            deploy(name, cfg, role_arn, a.image, a.mode)
    for name, cfg in targets.items():
        test(name, cfg)
    log("\nDONE. Endpoints: " + ", ".join(c["endpoint"] for c in targets.values()))


if __name__ == "__main__":
    main()
