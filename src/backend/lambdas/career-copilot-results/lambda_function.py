import json
import os
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

ddb = boto3.resource("dynamodb")
TABLE_NAME = os.environ.get("RESULTS_TABLE", "UserResults")
GSI_NAME = os.environ.get("ANALYSIS_ID_INDEX", "analysis_id-index")
table = ddb.Table(TABLE_NAME)


def _decimal_default(obj):
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    raise TypeError


def caller_id(event):
    """Cognito user id (sub) from the API Gateway JWT authorizer. None if the route has no authorizer."""
    claims = (((event.get("requestContext") or {}).get("authorizer") or {}).get("jwt") or {}).get("claims") or {}
    return claims.get("sub")


def _response(status_code: int, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET,OPTIONS",
        },
        "body": json.dumps(body, default=_decimal_default, ensure_ascii=False),
    }



def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    if method == "OPTIONS":
        return _response(200, {"ok": True})

    path_params = event.get("pathParameters") or {}
    query_params = event.get("queryStringParameters") or {}

    analysis_id = path_params.get("id")
    # Signed-in user from the Cognito token. When present, ?user_id= is ignored, so users can only
    # read their OWN analyses (no cross-user reads, no table-wide lookup by analysis id).
    token_user = caller_id(event)
    user_id = token_user or query_params.get("user_id")

    # Case 1: GET /results/{id}
    if analysis_id:
        if user_id:  # always true for signed-in users -> direct lookup on (user_id, analysis_id)
            resp = table.get_item(Key={"user_id": user_id, "analysis_id": analysis_id})
            item = resp.get("Item")
        else:
            resp = table.query(
                IndexName=GSI_NAME,
                KeyConditionExpression=Key("analysis_id").eq(analysis_id),
                Limit=1,
            )
            items = resp.get("Items", [])
            item = items[0] if items else None

        if not item:
            return _response(404, {"error": f"Analysis '{analysis_id}' not found."})
        return _response(200, item)

    # Case 2: GET /results?user_id=xxx (User History screen)
    if user_id:
        resp = table.query(
            KeyConditionExpression=Key("user_id").eq(user_id),
            ScanIndexForward=False,
            Limit=25,
        )
        items = sorted(resp.get("Items", []), key=lambda x: x.get("timestamp", ""), reverse=True)
        return _response(200, {"user_id": user_id, "count": len(items), "results": items})

    return _response(400, {"error": "Provide either /results/{id} or ?user_id=..."})