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


LIST_SPEC = {"interview": ("questions", "question"), "skill_plan": ("weeks", "skill")}


def _json_objects(text):
    """Yields every JSON object that can be decoded, scanning left to right (outermost first)."""
    decoder = json.JSONDecoder()
    pos = text.find("{")
    while pos != -1:
        try:
            obj, end = decoder.raw_decode(text, pos)
            if isinstance(obj, dict):
                yield obj
                pos = text.find("{", end)
                continue
        except json.JSONDecodeError:
            pass
        pos = text.find("{", pos + 1)


def parse_json(text, kind):
    """Turns the model output into {list_key: [...]} even when the model
    - wraps it correctly:            {"questions": [...]}
    - adds text / ``` fences / a second object after it
    - returns the items as separate objects:  {"question": ...} {"question": ...}
    - gets cut off mid-answer (the complete items are kept)."""
    list_key, item_key = LIST_SPEC[kind]
    text = (text or "").strip()

    for obj in _json_objects(text):
        if isinstance(obj.get(list_key), list) and obj[list_key]:
            return {list_key: obj[list_key]}

    # Fallback: collect the individual items (also recovers a truncated list)
    items, decoder, pos = [], json.JSONDecoder(), text.find("{")
    while pos != -1:
        try:
            obj, _ = decoder.raw_decode(text, pos)
            if isinstance(obj, dict) and item_key in obj:
                items.append(obj)
        except json.JSONDecodeError:
            pass
        pos = text.find("{", pos + 1)
    if items:
        return {list_key: items}
    raise json.JSONDecodeError("No usable JSON found", text, 0)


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
        max_tokens = 1200 if kind == "cover_letter" else 2500  # 8 questions / 6-week plan need more room
        text, stop_reason, usage = call_bedrock(user_data, instructions, reference, max_tokens)

        # Masking (e.g. an email replaced by {EMAIL}) also reports guardrail_intervened,
        # so only treat it as blocked when the guardrail replaced the whole answer.
        if stop_reason == "guardrail_intervened" and BLOCKED_MSG in text:
            return respond(422, {"error": "The AI response was blocked by safety guardrails. Please edit your input and try again."})

        result = {"type": kind, "model": MODEL_ID, "usage": usage, "sources": sources}
        if kind == "cover_letter":
            result["text"] = text.strip()
        else:
            try:
                parsed = parse_json(text, kind)
            except json.JSONDecodeError:
                # one retry: the model occasionally returns unusable output
                print("Copilot JSON parse failed, retrying. Output start:", text[:300].replace("\n", " "))
                text, stop_reason, usage = call_bedrock(user_data, instructions, reference, max_tokens)
                parsed = parse_json(text, kind)
            result.update(parsed)
        return respond(200, result)

    except json.JSONDecodeError:
        print("Copilot JSON parse failed")
        return respond(502, {"error": "The AI returned an unexpected format. Please click Generate again."})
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

