"""
Career Copilot - RAG setup (Amazon Bedrock Knowledge Base on Amazon S3 Vectors)

What it does:
  1. Checks the embedding model (Titan Text Embeddings V2) is available
  2. Uploads the career-guidance docs in ./kb_docs to a private S3 bucket
  3. Creates an S3 Vectors bucket + index (vector store)
  4. Creates an IAM role for the Knowledge Base
  5. Creates the Bedrock Knowledge Base
  6. Creates the S3 data source and runs ingestion (chunk + embed)
  7. Tests retrieval with sample questions
  8. (optional) Gives the Copilot Lambda permission + KB_ID env var

Run (AWS CloudShell or any machine with AWS credentials, region us-east-1):
    pip install -U boto3
    python rag_setup.py              # setup + test
    python rag_setup.py --connect-lambda   # also connect career-copilot-genai Lambda

Folder layout:
    genai/
      rag_setup.py
      rag_query.py
      copilot_lambda.py
      kb_docs/*.md
"""

import argparse
import json
import time
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

REGION = "us-east-1"
KB_NAME = "career-copilot-kb"
KB_ROLE = "career-copilot-kb-role"
INDEX = "career-guidance-index"
LAMBDA_FN = "career-copilot-genai"
LAMBDA_ROLE = "career-copilot-bedrock-role"
EMBED_MODEL = "amazon.titan-embed-text-v2:0"
EMBED_DIM = 1024
DOCS_DIR = Path(__file__).parent / "kb_docs"

session = boto3.Session(region_name=REGION)
sts = session.client("sts")
s3 = session.client("s3")
s3v = session.client("s3vectors")
iam = session.client("iam")
br_runtime = session.client("bedrock-runtime")
br_agent = session.client("bedrock-agent")
br_agent_rt = session.client("bedrock-agent-runtime")
lam = session.client("lambda")

ACCOUNT = sts.get_caller_identity()["Account"]
DOCS_BUCKET = f"career-copilot-kb-docs-{ACCOUNT}"
VEC_BUCKET = f"career-copilot-vectors-{ACCOUNT}"
EMBED_ARN = f"arn:aws:bedrock:{REGION}::foundation-model/{EMBED_MODEL}"


def step(msg):
    print(f"\n== {msg}")


# 1 ---------------------------------------------------------------------------
def check_embeddings():
    step("1/7 Checking embedding model access")
    resp = br_runtime.invoke_model(
        modelId=EMBED_MODEL,
        body=json.dumps({"inputText": "hello"}),
        contentType="application/json",
    )
    dim = len(json.loads(resp["body"].read())["embedding"])
    print(f"   OK - {EMBED_MODEL} returns {dim}-dim vectors")


# 2 ---------------------------------------------------------------------------
def upload_docs():
    step("2/7 Uploading career-guidance docs to private S3 bucket")
    try:
        s3.head_bucket(Bucket=DOCS_BUCKET)
    except ClientError:
        s3.create_bucket(Bucket=DOCS_BUCKET)  # us-east-1 needs no LocationConstraint
    s3.put_public_access_block(
        Bucket=DOCS_BUCKET,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True, "IgnorePublicAcls": True,
            "BlockPublicPolicy": True, "RestrictPublicBuckets": True,
        },
    )
    files = sorted(DOCS_DIR.glob("*.md"))
    if not files:
        raise SystemExit(f"No .md files found in {DOCS_DIR}")
    for f in files:
        s3.upload_file(str(f), DOCS_BUCKET, f"docs/{f.name}")
        print(f"   uploaded {f.name}")


# 3 ---------------------------------------------------------------------------
def create_vector_store():
    step("3/7 Creating vector store (Amazon S3 Vectors)")
    try:
        s3v.get_vector_bucket(vectorBucketName=VEC_BUCKET)
    except ClientError:
        s3v.create_vector_bucket(vectorBucketName=VEC_BUCKET)
    try:
        idx = s3v.get_index(vectorBucketName=VEC_BUCKET, indexName=INDEX)
    except ClientError:
        s3v.create_index(
            vectorBucketName=VEC_BUCKET,
            indexName=INDEX,
            dataType="float32",
            dimension=EMBED_DIM,
            distanceMetric="cosine",
            # Bedrock stores chunk text + metadata here; must be non-filterable (size limits)
            metadataConfiguration={"nonFilterableMetadataKeys": ["AMAZON_BEDROCK_TEXT", "AMAZON_BEDROCK_METADATA"]},
        )
        idx = s3v.get_index(vectorBucketName=VEC_BUCKET, indexName=INDEX)
    arn = idx["index"]["indexArn"]
    print(f"   index: {arn}")
    return arn


# 4 ---------------------------------------------------------------------------
def create_kb_role():
    step("4/7 IAM role for the Knowledge Base")
    trust = {
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Principal": {"Service": "bedrock.amazonaws.com"},
            "Action": "sts:AssumeRole",
            "Condition": {"StringEquals": {"aws:SourceAccount": ACCOUNT}},
        }],
    }
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {"Effect": "Allow", "Action": "bedrock:InvokeModel", "Resource": EMBED_ARN},
            {"Effect": "Allow", "Action": ["s3:GetObject", "s3:ListBucket"],
             "Resource": [f"arn:aws:s3:::{DOCS_BUCKET}", f"arn:aws:s3:::{DOCS_BUCKET}/*"]},
            {"Effect": "Allow",
             "Action": ["s3vectors:PutVectors", "s3vectors:GetVectors", "s3vectors:DeleteVectors",
                        "s3vectors:QueryVectors", "s3vectors:GetIndex", "s3vectors:ListVectors"],
             "Resource": [f"arn:aws:s3vectors:{REGION}:{ACCOUNT}:bucket/{VEC_BUCKET}",
                          f"arn:aws:s3vectors:{REGION}:{ACCOUNT}:bucket/{VEC_BUCKET}/index/*"]},
        ],
    }
    new = False
    try:
        role = iam.get_role(RoleName=KB_ROLE)
    except ClientError:
        role = iam.create_role(RoleName=KB_ROLE, AssumeRolePolicyDocument=json.dumps(trust))
        new = True
    iam.put_role_policy(RoleName=KB_ROLE, PolicyName="kb-access", PolicyDocument=json.dumps(policy))
    if new:
        print("   waiting 15s for the new role to propagate...")
        time.sleep(15)
    return role["Role"]["Arn"]


# 5 ---------------------------------------------------------------------------
def create_knowledge_base(role_arn, index_arn):
    step("5/7 Bedrock Knowledge Base")
    kb_id = None
    for kb in br_agent.list_knowledge_bases()["knowledgeBaseSummaries"]:
        if kb["name"] == KB_NAME:
            kb_id = kb["knowledgeBaseId"]
    if not kb_id:
        kb_id = br_agent.create_knowledge_base(
            name=KB_NAME,
            description="Career Copilot career-guidance docs",
            roleArn=role_arn,
            knowledgeBaseConfiguration={
                "type": "VECTOR",
                "vectorKnowledgeBaseConfiguration": {"embeddingModelArn": EMBED_ARN},
            },
            storageConfiguration={"type": "S3_VECTORS", "s3VectorsConfiguration": {"indexArn": index_arn}},
        )["knowledgeBase"]["knowledgeBaseId"]
    for _ in range(60):
        status = br_agent.get_knowledge_base(knowledgeBaseId=kb_id)["knowledgeBase"]["status"]
        if status in ("ACTIVE", "FAILED"):
            break
        time.sleep(5)
    print(f"   KB {kb_id} is {status}")
    if status != "ACTIVE":
        raise SystemExit("Knowledge Base did not become ACTIVE")
    return kb_id


# 6 ---------------------------------------------------------------------------
def ingest(kb_id):
    step("6/7 Data source + ingestion (chunk 300 tokens, 15% overlap)")
    sources = br_agent.list_data_sources(knowledgeBaseId=kb_id)["dataSourceSummaries"]
    if sources:
        ds_id = sources[0]["dataSourceId"]
    else:
        ds_id = br_agent.create_data_source(
            knowledgeBaseId=kb_id,
            name="career-docs-s3",
            dataSourceConfiguration={
                "type": "S3",
                "s3Configuration": {"bucketArn": f"arn:aws:s3:::{DOCS_BUCKET}", "inclusionPrefixes": ["docs/"]},
            },
            vectorIngestionConfiguration={
                "chunkingConfiguration": {
                    "chunkingStrategy": "FIXED_SIZE",
                    "fixedSizeChunkingConfiguration": {"maxTokens": 300, "overlapPercentage": 15},
                }
            },
        )["dataSource"]["dataSourceId"]
    job_id = br_agent.start_ingestion_job(knowledgeBaseId=kb_id, dataSourceId=ds_id)["ingestionJob"]["ingestionJobId"]
    for _ in range(120):
        job = br_agent.get_ingestion_job(knowledgeBaseId=kb_id, dataSourceId=ds_id, ingestionJobId=job_id)["ingestionJob"]
        if job["status"] in ("COMPLETE", "FAILED", "STOPPED"):
            break
        time.sleep(5)
    print(f"   status: {job['status']}")
    print(f"   stats : {job.get('statistics')}")
    if job["status"] != "COMPLETE":
        raise SystemExit(f"Ingestion failed: {job.get('failureReasons')}")
    return ds_id


# 7 ---------------------------------------------------------------------------
def test_retrieval(kb_id):
    step("7/7 Test retrieval with sample questions")
    for q in ["free course to learn MLOps",
              "median salary for a mid-level data scientist in Egypt",
              "how to answer behavioural interview questions"]:
        res = br_agent_rt.retrieve(
            knowledgeBaseId=kb_id,
            retrievalQuery={"text": q},
            retrievalConfiguration={"vectorSearchConfiguration": {"numberOfResults": 2}},
        )["retrievalResults"]
        print(f"\n   Q: {q}")
        for r in res:
            src = r["location"]["s3Location"]["uri"].rsplit("/", 1)[-1]
            text = " ".join(r["content"]["text"].split())[:160]
            print(f"   - [{src} | score {r.get('score', 0):.2f}] {text}...")


# optional --------------------------------------------------------------------
def connect_lambda(kb_id):
    step("Connecting Copilot Lambda to the Knowledge Base")
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {"Effect": "Allow", "Action": ["bedrock:InvokeModel", "bedrock:Converse", "bedrock:ApplyGuardrail"], "Resource": "*"},
            {"Effect": "Allow", "Action": "bedrock:Retrieve",
             "Resource": f"arn:aws:bedrock:{REGION}:{ACCOUNT}:knowledge-base/{kb_id}"},
        ],
    }
    iam.put_role_policy(RoleName=LAMBDA_ROLE, PolicyName="bedrock-invoke", PolicyDocument=json.dumps(policy))
    env = lam.get_function_configuration(FunctionName=LAMBDA_FN).get("Environment", {}).get("Variables", {})
    env["KB_ID"] = kb_id  # keeps MODEL_ID / GUARDRAIL_ID / GUARDRAIL_VERSION
    lam.update_function_configuration(FunctionName=LAMBDA_FN, Environment={"Variables": env})
    print(f"   {LAMBDA_FN} env: {env}")
    print("   NOTE: upload the new copilot_lambda.py code to the Lambda too (it contains retrieve_context).")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--connect-lambda", action="store_true")
    args = ap.parse_args()

    print(f"Account {ACCOUNT} | region {REGION}")
    check_embeddings()
    upload_docs()
    index_arn = create_vector_store()
    role_arn = create_kb_role()
    kb_id = create_knowledge_base(role_arn, index_arn)
    ingest(kb_id)
    test_retrieval(kb_id)
    if args.connect_lambda:
        connect_lambda(kb_id)
    print(f"\nDONE. KB_ID = {kb_id}")


if __name__ == "__main__":
    main()
