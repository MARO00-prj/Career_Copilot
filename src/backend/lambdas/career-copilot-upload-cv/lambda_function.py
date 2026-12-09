import base64
import io
import json
import os
import re
import uuid
from pathlib import Path

import boto3
from docx import Document
from pypdf import PdfReader

s3 = boto3.client("s3")
textract = boto3.client("textract")

CV_BUCKET = os.environ["CV_BUCKET"]
ENABLE_TEXTRACT_FALLBACK = os.environ.get("ENABLE_TEXTRACT_FALLBACK", "false").lower() == "true"
MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MB limit


def _response(status_code: int, body: dict):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type,Authorization,x-filename,x-user-id",
            "Access-Control-Allow-Methods": "POST,OPTIONS",
        },
        "body": json.dumps(body, ensure_ascii=False),
    }


def caller_id(event):
    """Cognito user id (sub) from the API Gateway JWT authorizer. None if the route has no authorizer."""
    claims = (((event.get("requestContext") or {}).get("authorizer") or {}).get("jwt") or {}).get("claims") or {}
    return claims.get("sub")


def _extract_pdf_text(file_bytes: bytes) -> tuple[str, str]:
    reader = PdfReader(io.BytesIO(file_bytes))
    text = "\n".join((page.extract_text() or "") for page in reader.pages).strip()
    if len(text) >= 40:
        return text, "pypdf"

    # Fallback for scanned single-page PDFs (only if enabled & pypdf got no text)
    if ENABLE_TEXTRACT_FALLBACK and len(reader.pages) == 1:
        resp = textract.detect_document_text(Document={"Bytes": file_bytes})
        lines = [b["Text"] for b in resp.get("Blocks", []) if b.get("BlockType") == "LINE"]
        ocr_text = "\n".join(lines).strip()
        if ocr_text:
            return ocr_text, "textract_ocr"

    return text, "pypdf"


def _extract_docx_text(file_bytes: bytes) -> tuple[str, str]:
    doc = Document(io.BytesIO(file_bytes))
    parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts).strip(), "python-docx"


def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "POST")
    if method == "OPTIONS":
        return _response(200, {"ok": True})

    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    content_type = headers.get("content-type", "")
    raw_body = event.get("body") or ""
    is_b64 = bool(event.get("isBase64Encoded", False))

    try:
        if "application/json" in content_type or raw_body.lstrip().startswith("{"):
            body_str = base64.b64decode(raw_body).decode("utf-8") if is_b64 else raw_body
            payload = json.loads(body_str)
            filename = str(payload.get("filename", "cv.pdf"))
            user_id = str(payload.get("user_id", "anonymous"))
            file_b64 = payload.get("file_base64", "")
            if "," in file_b64 and file_b64.startswith("data:"):
                file_b64 = file_b64.split(",", 1)[1]
            if not file_b64:
                return _response(400, {"error": "Missing 'file_base64' in JSON body."})
            file_bytes = base64.b64decode(file_b64)
        else:
            filename = headers.get("x-filename", "cv.pdf")
            user_id = headers.get("x-user-id", "anonymous")
            file_bytes = base64.b64decode(raw_body) if is_b64 else raw_body.encode("utf-8")
    except Exception as e:
        return _response(400, {"error": f"Invalid upload payload: {str(e)}"})

    # Signed-in user from the Cognito token overrides any user_id sent by the client
    user_id = caller_id(event) or user_id

    ext = Path(filename).suffix.lower()
    if ext not in {".pdf", ".docx", ".txt"}:
        return _response(400, {"error": f"Unsupported file format '{ext}'. Use .pdf, .docx, or .txt."})
    if not file_bytes or len(file_bytes) > MAX_FILE_BYTES:
        return _response(400, {"error": "File is empty or exceeds 5 MB limit."})

    # Sanitize user_id for S3 key
    safe_user = re.sub(r"[^a-zA-Z0-9_\-]", "_", user_id)[:64] or "anonymous"
    cv_id = str(uuid.uuid4())
    s3_key = f"cvs/{safe_user}/{cv_id}{ext}"

    # 1. Store original CV privately in S3 (encrypted at rest)
    s3.put_object(
        Bucket=CV_BUCKET,
        Key=s3_key,
        Body=file_bytes,
        ServerSideEncryption="AES256",
        ContentType=content_type or "application/octet-stream",
    )

    # 2. Extract plain text
    try:
        if ext == ".pdf":
            cv_text, method_used = _extract_pdf_text(file_bytes)
        elif ext == ".docx":
            cv_text, method_used = _extract_docx_text(file_bytes)
        else:
            cv_text, method_used = file_bytes.decode("utf-8", errors="ignore").strip(), "plain-text"
    except Exception as e:
        return _response(422, {"error": f"Failed to extract text from {ext}: {str(e)}"})

    cv_text = re.sub(r"[ \t]+", " ", cv_text).strip()
    if not cv_text:
        return _response(422, {"error": "No readable text found. If this is a multi-page scanned PDF, upload a text-based PDF or DOCX."})

    # Note: Do NOT log cv_text (avoid storing PII in CloudWatch Logs)
    print(json.dumps({"event": "cv_uploaded", "cv_id": cv_id, "ext": ext, "method": method_used, "chars": len(cv_text)}))

    return _response(200, {
        "cv_id": cv_id,
        "user_id": safe_user,
        "s3_key": s3_key,
        "filename": filename,
        "extraction_method": method_used,
        "char_count": len(cv_text),
        "cv_text": cv_text,
    })