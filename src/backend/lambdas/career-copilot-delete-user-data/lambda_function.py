import json
import os
import boto3
from boto3.dynamodb.conditions import Key

dynamodb = boto3.resource("dynamodb")
s3 = boto3.client("s3")

RESULTS_TABLE = os.environ.get("RESULTS_TABLE", "UserResults")
CV_BUCKET = os.environ.get("CV_BUCKET", "career-copilot-cvs-405517818423")

CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Access-Control-Allow-Methods": "DELETE,OPTIONS",
    "Content-Type": "application/json",
}


def respond(code, body):
    return {"statusCode": code, "headers": CORS, "body": json.dumps(body, ensure_ascii=False)}


def caller_id(event):
    """Cognito user id (sub) from the API Gateway JWT authorizer. None if the route has no authorizer."""
    claims = (((event.get("requestContext") or {}).get("authorizer") or {}).get("jwt") or {}).get("claims") or {}
    return claims.get("sub")


def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method") or event.get("httpMethod")
    if method == "OPTIONS":
        return respond(200, {})

    path_params = event.get("pathParameters") or {}
    query_params = event.get("queryStringParameters") or {}
    token_user = caller_id(event)
    user_id = (token_user or path_params.get("user_id") or query_params.get("user_id") or "").strip()

    if not user_id and not token_user:
        try:
            body = json.loads(event.get("body") or "{}")
            user_id = str(body.get("user_id") or "").strip()
        except Exception:
            pass

    if not user_id or user_id == "anonymous":
        return respond(400, {"error": "Valid user_id is required"})

    table = dynamodb.Table(RESULTS_TABLE)

    # DELETE /results/{id}  -> delete ONE analysis of the signed-in user
    analysis_id = path_params.get("id")
    if analysis_id:
        resp = table.get_item(Key={"user_id": user_id, "analysis_id": analysis_id})
        if "Item" not in resp:
            return respond(404, {"error": f"Analysis '{analysis_id}' not found."})
        table.delete_item(Key={"user_id": user_id, "analysis_id": analysis_id})
        return respond(200, {"status": "deleted", "analysis_id": analysis_id})

    # DELETE /results  -> delete ALL data of the signed-in user (DynamoDB + CV files)
    # 1) Query all items for this user_id (Partition Key) and delete them
    deleted_results = 0
    query_kwargs = {"KeyConditionExpression": Key("user_id").eq(user_id)}
    while True:
        resp = table.query(**query_kwargs)
        for item in resp.get("Items", []):
            table.delete_item(
                Key={
                    "user_id": item["user_id"],
                    "analysis_id": item["analysis_id"],
                }
            )
            deleted_results += 1
        if "LastEvaluatedKey" not in resp:
            break
        query_kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]

    # 2) Delete all CV objects under cvs/<user_id>/
    deleted_files = 0
    prefix = f"cvs/{user_id}/"
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=CV_BUCKET, Prefix=prefix):
        contents = page.get("Contents", [])
        if contents:
            objs = [{"Key": obj["Key"]} for obj in contents]
            s3.delete_objects(Bucket=CV_BUCKET, Delete={"Objects": objs})
            deleted_files += len(objs)

    return respond(
        200,
        {
            "status": "deleted",
            "user_id": user_id,
            "deleted_results_count": deleted_results,
            "deleted_s3_files_count": deleted_files,
        },
    )