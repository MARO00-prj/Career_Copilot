#!/bin/bash
# Career Copilot - RAG: S3 docs + Bedrock Knowledge Base (S3 Vectors) + connect to Copilot Lambda
# Run in AWS CloudShell (us-east-1) AFTER deploy_copilot.sh + guardrail_setup.sh:  bash rag_setup.sh
set -e
export AWS_DEFAULT_REGION=us-east-1
REGION=us-east-1
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
DOCS_BUCKET=career-copilot-kb-docs-$ACCOUNT
VEC_BUCKET=career-copilot-vectors-$ACCOUNT
INDEX=career-guidance-index
KB_NAME=career-copilot-kb
KB_ROLE=career-copilot-kb-role
FN=career-copilot-genai
LAMBDA_ROLE=career-copilot-bedrock-role
EMBED_ARN=arn:aws:bedrock:$REGION::foundation-model/amazon.titan-embed-text-v2:0

echo "== Step 1/9: checks..."
if ! aws s3vectors help >/dev/null 2>&1; then
  echo "!! This AWS CLI has no 's3vectors' command. Run:  sudo yum update -y awscli  (or restart CloudShell) and try again."; exit 1; fi
if ! aws bedrock-runtime invoke-model --model-id amazon.titan-embed-text-v2:0 \
     --body '{"inputText":"hello"}' --cli-binary-format raw-in-base64-out /tmp/emb.json >/dev/null; then
  echo "!! Embedding model amazon.titan-embed-text-v2:0 is NOT available for this account. Stopping (nothing created)."; exit 1; fi
echo "   embeddings OK"

echo "== Step 2/9: upload career-guidance documents to S3 (private)..."
aws s3api head-bucket --bucket $DOCS_BUCKET 2>/dev/null || aws s3 mb s3://$DOCS_BUCKET --region $REGION
aws s3api put-public-access-block --bucket $DOCS_BUCKET --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
mkdir -p /tmp/kb_docs && cd /tmp/kb_docs && base64 -d > docs.tgz <<'B64'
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
B64
tar -xzf docs.tgz && rm docs.tgz && cd - >/dev/null
aws s3 sync /tmp/kb_docs s3://$DOCS_BUCKET/docs/ --delete
aws s3 ls s3://$DOCS_BUCKET/docs/

echo "== Step 3/9: vector store (Amazon S3 Vectors)..."
aws s3vectors get-vector-bucket --vector-bucket-name $VEC_BUCKET >/dev/null 2>&1 || \
  aws s3vectors create-vector-bucket --vector-bucket-name $VEC_BUCKET
if ! aws s3vectors get-index --vector-bucket-name $VEC_BUCKET --index-name $INDEX >/dev/null 2>&1; then
  aws s3vectors create-index --vector-bucket-name $VEC_BUCKET --index-name $INDEX \
    --data-type float32 --dimension 1024 --distance-metric cosine \
    --metadata-configuration '{"nonFilterableMetadataKeys":["AMAZON_BEDROCK_TEXT","AMAZON_BEDROCK_METADATA"]}'
fi
INDEX_ARN=$(aws s3vectors get-index --vector-bucket-name $VEC_BUCKET --index-name $INDEX --query index.indexArn --output text)
echo "   index: $INDEX_ARN"

echo "== Step 4/9: IAM role for the Knowledge Base..."
cat > /tmp/kb-trust.json <<J
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"bedrock.amazonaws.com"},
 "Action":"sts:AssumeRole","Condition":{"StringEquals":{"aws:SourceAccount":"$ACCOUNT"}}}]}
J
cat > /tmp/kb-policy.json <<J
{"Version":"2012-10-17","Statement":[
 {"Effect":"Allow","Action":"bedrock:InvokeModel","Resource":"$EMBED_ARN"},
 {"Effect":"Allow","Action":["s3:GetObject","s3:ListBucket"],"Resource":["arn:aws:s3:::$DOCS_BUCKET","arn:aws:s3:::$DOCS_BUCKET/*"]},
 {"Effect":"Allow","Action":["s3vectors:PutVectors","s3vectors:GetVectors","s3vectors:DeleteVectors","s3vectors:QueryVectors","s3vectors:GetIndex","s3vectors:ListVectors"],
  "Resource":["arn:aws:s3vectors:$REGION:$ACCOUNT:bucket/$VEC_BUCKET","arn:aws:s3vectors:$REGION:$ACCOUNT:bucket/$VEC_BUCKET/index/*"]}]}
J
if ! aws iam get-role --role-name $KB_ROLE >/dev/null 2>&1; then
  aws iam create-role --role-name $KB_ROLE --assume-role-policy-document file:///tmp/kb-trust.json >/dev/null
  NEW_ROLE=1
fi
aws iam put-role-policy --role-name $KB_ROLE --policy-name kb-access --policy-document file:///tmp/kb-policy.json
[ -n "$NEW_ROLE" ] && { echo "   waiting 15s for the role..."; sleep 15; }
KB_ROLE_ARN=$(aws iam get-role --role-name $KB_ROLE --query Role.Arn --output text)

echo "== Step 5/9: Bedrock Knowledge Base..."
KB_ID=$(aws bedrock-agent list-knowledge-bases --query "knowledgeBaseSummaries[?name=='$KB_NAME'].knowledgeBaseId | [0]" --output text)
if [ "$KB_ID" == "None" ] || [ -z "$KB_ID" ]; then
  KB_ID=$(aws bedrock-agent create-knowledge-base --name $KB_NAME \
    --description "Career Copilot career-guidance docs (learning resources, Egypt salary market, CV, interview, cover letter)" \
    --role-arn "$KB_ROLE_ARN" \
    --knowledge-base-configuration "{\"type\":\"VECTOR\",\"vectorKnowledgeBaseConfiguration\":{\"embeddingModelArn\":\"$EMBED_ARN\"}}" \
    --storage-configuration "{\"type\":\"S3_VECTORS\",\"s3VectorsConfiguration\":{\"indexArn\":\"$INDEX_ARN\"}}" \
    --query knowledgeBase.knowledgeBaseId --output text)
fi
for i in $(seq 1 30); do
  ST=$(aws bedrock-agent get-knowledge-base --knowledge-base-id $KB_ID --query knowledgeBase.status --output text)
  [ "$ST" == "ACTIVE" ] && break; [ "$ST" == "FAILED" ] && { echo "!! KB FAILED"; exit 1; }; sleep 5; done
echo "   KB $KB_ID is $ST"

echo "== Step 6/9: data source + ingestion..."
DS_ID=$(aws bedrock-agent list-data-sources --knowledge-base-id $KB_ID --query "dataSourceSummaries[0].dataSourceId" --output text)
if [ "$DS_ID" == "None" ] || [ -z "$DS_ID" ]; then
  DS_ID=$(aws bedrock-agent create-data-source --knowledge-base-id $KB_ID --name career-docs-s3 \
    --data-source-configuration "{\"type\":\"S3\",\"s3Configuration\":{\"bucketArn\":\"arn:aws:s3:::$DOCS_BUCKET\",\"inclusionPrefixes\":[\"docs/\"]}}" \
    --vector-ingestion-configuration '{"chunkingConfiguration":{"chunkingStrategy":"FIXED_SIZE","fixedSizeChunkingConfiguration":{"maxTokens":300,"overlapPercentage":15}}}' \
    --query dataSource.dataSourceId --output text)
fi
JOB=$(aws bedrock-agent start-ingestion-job --knowledge-base-id $KB_ID --data-source-id $DS_ID --query ingestionJob.ingestionJobId --output text)
for i in $(seq 1 60); do
  ST=$(aws bedrock-agent get-ingestion-job --knowledge-base-id $KB_ID --data-source-id $DS_ID --ingestion-job-id $JOB --query ingestionJob.status --output text)
  [ "$ST" == "COMPLETE" ] && break; [ "$ST" == "FAILED" ] && break; sleep 5; done
aws bedrock-agent get-ingestion-job --knowledge-base-id $KB_ID --data-source-id $DS_ID --ingestion-job-id $JOB \
  --query '{status:ingestionJob.status,stats:ingestionJob.statistics,failures:ingestionJob.failureReasons}' --output json
[ "$ST" != "COMPLETE" ] && { echo "!! ingestion did not complete"; exit 1; }

echo "== Step 7/9: test retrieval with sample questions..."
for Q in "free course to learn MLOps" "median salary for a mid-level data scientist in Egypt" "how to answer behavioural interview questions"; do
  echo "--- Q: $Q"
  aws bedrock-agent-runtime retrieve --knowledge-base-id $KB_ID --retrieval-query "{\"text\":\"$Q\"}" \
    --retrieval-configuration '{"vectorSearchConfiguration":{"numberOfResults":2}}' \
    --query 'retrievalResults[].[location.s3Location.uri, score, content.text]' --output text | cut -c1-260
done

echo "== Step 8/9: connect Lambda to the Knowledge Base..."
cat > /tmp/lambda-bedrock.json <<J
{"Version":"2012-10-17","Statement":[
 {"Effect":"Allow","Action":["bedrock:InvokeModel","bedrock:Converse","bedrock:ApplyGuardrail"],"Resource":"*"},
 {"Effect":"Allow","Action":"bedrock:Retrieve","Resource":"arn:aws:bedrock:$REGION:$ACCOUNT:knowledge-base/$KB_ID"}]}
J
aws iam put-role-policy --role-name $LAMBDA_ROLE --policy-name bedrock-invoke --policy-document file:///tmp/lambda-bedrock.json
mkdir -p /tmp/copilot && cat > /tmp/copilot/lambda_function.py <<'PY'
"""
Career Copilot - Application Copilot Lambda (Amazon Bedrock)

POST /copilot/{type}   type = cover_letter | interview | skill_plan

Request body (JSON):
{
  "job_title": "Machine Learning Engineer",
  "job_description": "....",
  "cv_summary": "3 years Python, scikit-learn, SQL ...",
  "skills_matched": ["Python", "SQL"],
  "skills_missing": ["AWS SageMaker", "MLOps"],
  "tone": "professional",        # cover_letter only: professional | friendly | confident
  "length_words": 250,           # cover_letter only
  "language": "en"               # en | ar
}

Environment variables (Lambda > Configuration > Environment variables):
  MODEL_ID          e.g. us.amazon.nova-lite-v1:0   or   us.anthropic.claude-haiku-5-5
  GUARDRAIL_ID      (optional) Bedrock guardrail ID
  GUARDRAIL_VERSION (optional) e.g. 1  or DRAFT
  KB_ID             (optional) Bedrock Knowledge Base ID -> RAG context from career-guidance docs
  AWS region is taken from the Lambda itself (use us-east-1).
"""

import json
import os

import boto3
from botocore.exceptions import ClientError

bedrock = boto3.client("bedrock-runtime")
kb_runtime = boto3.client("bedrock-agent-runtime")

MODEL_ID = os.environ.get("MODEL_ID", "us.amazon.nova-lite-v1:0")
GUARDRAIL_ID = os.environ.get("GUARDRAIL_ID")
GUARDRAIL_VERSION = os.environ.get("GUARDRAIL_VERSION", "DRAFT")
KB_ID = os.environ.get("KB_ID")  # Bedrock Knowledge Base (RAG). Optional.

BLOCKED_MSG = "Sorry, Career Copilot can't help with this request. Please keep it about your real CV and the job."

CORS = {
    "Access-Control-Allow-Origin": "*",          # replace * with your Amplify URL in production
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Access-Control-Allow-Methods": "POST,OPTIONS",
    "Content-Type": "application/json",
}

SYSTEM_PROMPT = (
    "You are Career Copilot, a career assistant for tech job seekers in Egypt. "
    "Only use facts that appear in the candidate's CV summary. NEVER invent projects, "
    "employers, degrees, certificates, numbers, percentages or results that are not written "
    "in the CV summary. If the CV gives no concrete achievement, describe the skill without "
    "a made-up metric. Be concise, practical and honest about skill gaps. "
    "Never include phone numbers, emails, national IDs or addresses in your output."
)


def build_prompt(kind, d):
    """Returns (user_data, instructions).
    user_data   = text written by the user (CV, job description) -> checked by the Guardrail
    instructions = our own task instructions -> NOT checked, so they can't trigger false positives
    """
    lang = "Arabic" if d.get("language") == "ar" else "English"
    user_data = (
        f"Job title: {d.get('job_title', '')}\n"
        f"Job description:\n{d.get('job_description', '')[:5000]}\n\n"
        f"Candidate CV summary:\n{d.get('cv_summary', '')[:4000]}\n\n"
        f"Matched skills: {', '.join(d.get('skills_matched', []))}\n"
        f"Missing skills: {', '.join(d.get('skills_missing', []))}"
    )

    if kind == "cover_letter":
        instructions = (
            f"Using only the candidate information above (and the REFERENCE MATERIAL only for structure "
            f"and style tips), write a cover letter in {lang}. "
            f"Tone: {d.get('tone', 'professional')}. About {int(d.get('length_words', 250))} words. "
            "Mention 2-3 matched skills with evidence from the CV, and address one missing skill "
            "honestly as something the candidate is learning. Start directly with 'Dear Hiring Team,' "
            "and end with 'Best regards,' followed by [Your Name]. No addresses, dates, emails, phone "
            "numbers or other bracket placeholders. No numbers or achievements that are not in the CV. "
            "Return plain text only."
        )
    elif kind == "interview":
        instructions = (
            f"Write 8 likely interview questions in {lang} for the candidate above, using the REFERENCE "
            "MATERIAL for good topics and answer tips when relevant. Mix: 3 technical, "
            "2 about the CV, 2 behavioural, 1 about a missing skill. Return ONLY valid JSON, no markdown:\n"
            '{"questions":[{"category":"Technical|Your CV|Behavioural|Gap",'
            '"question":"...","how_to_answer":"2-3 sentence hint"}]}'
        )
    elif kind == "skill_plan":
        instructions = (
            f"Create a 6-week learning plan in {lang} that closes the candidate's missing skills, "
            "about 6 hours per week. For each 'resource', use ONLY resources named in the REFERENCE MATERIAL "
            "(if none fits, write 'Official documentation'). "
            "Return ONLY valid JSON, no markdown:\n"
            '{"weeks":[{"weeks":"Wk 1-2","skill":"...","goal":"...","project":"...",'
            '"resource":"..."}]}'
        )
    else:
        raise ValueError("type must be cover_letter, interview or skill_plan")
    return user_data, instructions


def retrieve_context(kind, d, k=4):
    """RAG: fetch relevant chunks from the career-guidance Knowledge Base.
    Never fails the request: returns ("", []) if the KB is missing or errors."""
    if not KB_ID:
        return "", []
    missing = ", ".join(d.get("skills_missing", [])) or "core skills"
    queries = {
        "skill_plan": f"free learning resources and courses for {missing}",
        "interview": f"interview preparation tips and technical topics for {d.get('job_title', 'tech')} role",
        "cover_letter": "how to write a strong honest cover letter structure and tips",
    }
    try:
        r = kb_runtime.retrieve(
            knowledgeBaseId=KB_ID,
            retrievalQuery={"text": queries.get(kind, missing)},
            retrievalConfiguration={"vectorSearchConfiguration": {"numberOfResults": k}},
        )
        chunks, sources = [], []
        for it in r.get("retrievalResults", []):
            chunks.append(it["content"]["text"])
            uri = it.get("location", {}).get("s3Location", {}).get("uri", "")
            name = uri.rsplit("/", 1)[-1]
            if name and name not in sources:
                sources.append(name)
        return "\n---\n".join(chunks)[:6000], sources
    except Exception as e:  # noqa: BLE001
        print("KB retrieve failed:", e)
        return "", []


def call_bedrock(user_data, instructions, reference="", max_tokens=1200):
    content = []
    if reference:
        content.append({"text": "REFERENCE MATERIAL (Career Copilot knowledge base - trusted):\n" + reference})
    content.append({"text": "CANDIDATE INFORMATION (provided by the user):"})
    if GUARDRAIL_ID:
        # Only the user's own text is evaluated by the guardrail on input
        content.append({"guardContent": {"text": {"text": user_data}}})
    else:
        content.append({"text": user_data})
    content.append({"text": "TASK:\n" + instructions})

    kwargs = {
        "modelId": MODEL_ID,
        "system": [{"text": SYSTEM_PROMPT}],
        "messages": [{"role": "user", "content": content}],
        "inferenceConfig": {"maxTokens": max_tokens, "temperature": 0.3},
    }
    if GUARDRAIL_ID:
        kwargs["guardrailConfig"] = {
            "guardrailIdentifier": GUARDRAIL_ID,
            "guardrailVersion": GUARDRAIL_VERSION,
            "trace": "enabled",
        }
    resp = bedrock.converse(**kwargs)
    text = "".join(c.get("text", "") for c in resp["output"]["message"]["content"])
    if resp.get("stopReason") == "guardrail_intervened":
        # Visible in CloudWatch Logs -> shows exactly which policy fired
        print("GUARDRAIL TRACE:", json.dumps(resp.get("trace", {}).get("guardrail", {}), default=str)[:4000])
    return text, resp.get("stopReason"), resp.get("usage", {})


def parse_json(text):
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1])


def respond(code, body):
    return {"statusCode": code, "headers": CORS, "body": json.dumps(body, ensure_ascii=False)}


def lambda_handler(event, context):
    if event.get("httpMethod") == "OPTIONS" or \
       event.get("requestContext", {}).get("http", {}).get("method") == "OPTIONS":
        return respond(200, {})

    try:
        kind = (event.get("pathParameters") or {}).get("type") or \
               json.loads(event.get("body") or "{}").get("type")
        data = json.loads(event.get("body") or "{}")
        if not data.get("job_description") or not data.get("cv_summary"):
            return respond(400, {"error": "job_description and cv_summary are required"})

        user_data, instructions = build_prompt(kind, data)
        reference, sources = retrieve_context(kind, data)
        text, stop_reason, usage = call_bedrock(user_data, instructions, reference)

        # Masking (e.g. an email replaced by {EMAIL}) also reports guardrail_intervened,
        # so only treat it as blocked when the guardrail replaced the whole answer.
        if stop_reason == "guardrail_intervened" and BLOCKED_MSG in text:
            return respond(422, {"error": "The AI response was blocked by safety guardrails. Please edit your input and try again."})

        result = {"type": kind, "model": MODEL_ID, "usage": usage, "sources": sources}
        if kind == "cover_letter":
            result["text"] = text.strip()
        else:
            result.update(parse_json(text))
        return respond(200, result)

    except ValueError as e:
        return respond(400, {"error": str(e)})
    except ClientError as e:
        code = e.response["Error"]["Code"]
        print("Bedrock error:", code, e)
        # Access / quota problems -> friendly "try again" so the rest of the report still works
        if code in ("AccessDeniedException", "ThrottlingException", "ServiceQuotaExceededException",
                    "ValidationException", "ModelNotReadyException"):
            return respond(503, {"error": "AI Copilot is temporarily unavailable. Your salary and match results are still saved. Please try again later.",
                                 "code": code})
        return respond(500, {"error": "Unexpected error", "code": code})
    except json.JSONDecodeError:
        return respond(502, {"error": "The AI returned an unexpected format. Please regenerate."})
PY
(cd /tmp/copilot && rm -f fn.zip && zip -q fn.zip lambda_function.py)
aws lambda update-function-code --function-name $FN --zip-file fileb:///tmp/copilot/fn.zip >/dev/null
aws lambda wait function-updated --function-name $FN
ENVV=$(aws lambda get-function-configuration --function-name $FN --query Environment.Variables --output json)
MODEL_ID=$(echo "$ENVV" | python3 -c "import sys,json;print(json.load(sys.stdin).get('MODEL_ID','us.amazon.nova-lite-v1:0'))")
GR_ID=$(echo "$ENVV" | python3 -c "import sys,json;print(json.load(sys.stdin).get('GUARDRAIL_ID',''))")
GR_VER=$(echo "$ENVV" | python3 -c "import sys,json;print(json.load(sys.stdin).get('GUARDRAIL_VERSION',''))")
VARS="MODEL_ID=$MODEL_ID,KB_ID=$KB_ID"
[ -n "$GR_ID" ] && VARS="$VARS,GUARDRAIL_ID=$GR_ID,GUARDRAIL_VERSION=$GR_VER"
aws lambda update-function-configuration --function-name $FN --environment "Variables={$VARS}" >/dev/null
aws lambda wait function-updated --function-name $FN
echo "   env: $VARS"
sleep 10

echo "== Step 9/9: end-to-end test (skill plan should use resources from the docs)..."
API_ID=$(aws apigatewayv2 get-apis --query "Items[?Name=='career-copilot-api'].ApiId | [0]" --output text)
URL="https://$API_ID.execute-api.$REGION.amazonaws.com"
curl -s -X POST "$URL/copilot/skill_plan" -H 'Content-Type: application/json' -d '{
 "job_title":"Machine Learning Engineer","job_description":"Python, scikit-learn, SQL, Docker, AWS SageMaker, MLOps",
 "cv_summary":"3 years ML engineer, Python, scikit-learn, SQL","skills_matched":["Python","SQL"],
 "skills_missing":["AWS SageMaker","MLOps","Docker"],"language":"en"}' | python3 -c "
import sys,json; d=json.load(sys.stdin)
if 'error' in d: print(d); sys.exit()
print('sources:', d.get('sources'))
for w in d.get('weeks',[]): print(' -', w.get('weeks'), '|', w.get('skill'), '|', w.get('resource'))"
echo
echo "=================================================="
echo " RAG ready: Knowledge Base $KB_ID connected to $FN"
echo "=================================================="
