"""Uploads genai/copilot_lambda.py to the live Lambda `career-copilot-genai`.

Run in CloudShell (same folder as copilot_lambda.py):
    python3 update_copilot_lambda.py
It keeps the function's existing handler name, environment variables and settings.
"""
import io
import zipfile

import boto3

FUNCTION = "career-copilot-genai"
lam = boto3.client("lambda", region_name="us-east-1")

handler = lam.get_function_configuration(FunctionName=FUNCTION)["Handler"]  # e.g. lambda_function.lambda_handler
module = handler.rsplit(".", 1)[0]

buf = io.BytesIO()
with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
    z.write("copilot_lambda.py", f"{module}.py")

lam.update_function_code(FunctionName=FUNCTION, ZipFile=buf.getvalue())
lam.get_waiter("function_updated_v2").wait(FunctionName=FUNCTION)
print(f"OK - {FUNCTION} updated (code saved as {module}.py, handler {handler})")
