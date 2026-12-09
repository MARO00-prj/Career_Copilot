"""
Career Copilot - Cognito (card 5.2) - PHASE 1: create login, do NOT lock the API yet.

Creates / reuses in us-east-1:
  - Cognito User Pool  career-copilot-users  (sign-in with e-mail, e-mail verification, strong passwords)
  - App client         career-copilot-web    (public client for the React/Amplify frontend, no secret)
  - JWT authorizer     cognito-jwt           on the HTTP API career-copilot-api (created, NOT attached yet)
  - (optional) a test user, password typed by you here (hidden), then signs in once to prove it works
Saves cognito_config.json  (pool id, client id, issuer, authorizer id - not secrets; the frontend needs them)

Run in AWS CloudShell:
    python3 cognito_setup.py
    python3 cognito_setup.py --test-user you@example.com     # also creates a test user (asks for a password)

Phase 2 (after the Lambdas read user_id from the token):  attach the authorizer to the routes.
"""
import argparse
import base64
import getpass
import json
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

REGION = "us-east-1"
POOL_NAME = "career-copilot-users"
CLIENT_NAME = "career-copilot-web"
API_NAME = "career-copilot-api"
AUTH_NAME = "cognito-jwt"

s = boto3.Session(region_name=REGION)
idp, apigw = s.client("cognito-idp"), s.client("apigatewayv2")


def log(m):
    print(m, flush=True)


def ensure_pool():
    log("== 1/4 User Pool")
    for page in idp.get_paginator("list_user_pools").paginate(MaxResults=60):
        for p in page["UserPools"]:
            if p["Name"] == POOL_NAME:
                log(f"   exists: {p['Id']}")
                return p["Id"]
    pool = idp.create_user_pool(
        PoolName=POOL_NAME,
        UsernameAttributes=["email"],
        AutoVerifiedAttributes=["email"],
        Policies={"PasswordPolicy": {"MinimumLength": 8, "RequireUppercase": True, "RequireLowercase": True,
                                     "RequireNumbers": True, "RequireSymbols": False,
                                     "TemporaryPasswordValidityDays": 7}},
        AccountRecoverySetting={"RecoveryMechanisms": [{"Priority": 1, "Name": "verified_email"}]},
        AdminCreateUserConfig={"AllowAdminCreateUserOnly": False},
        UsernameConfiguration={"CaseSensitive": False},
        Schema=[{"Name": "name", "AttributeDataType": "String", "Mutable": True, "Required": False}],
        VerificationMessageTemplate={"DefaultEmailOption": "CONFIRM_WITH_CODE",
                                     "EmailSubject": "Your Career Copilot verification code",
                                     "EmailMessage": "Welcome to Career Copilot! Your verification code is {####}"},
        UserPoolTags={"project": "career-copilot"},
    )["UserPool"]
    log(f"   created: {pool['Id']}")
    return pool["Id"]


def ensure_client(pool_id):
    log("== 2/4 App client (for the web app)")
    for c in idp.list_user_pool_clients(UserPoolId=pool_id, MaxResults=60)["UserPoolClients"]:
        if c["ClientName"] == CLIENT_NAME:
            log(f"   exists: {c['ClientId']}")
            return c["ClientId"]
    c = idp.create_user_pool_client(
        UserPoolId=pool_id, ClientName=CLIENT_NAME, GenerateSecret=False,
        ExplicitAuthFlows=["ALLOW_USER_SRP_AUTH", "ALLOW_USER_PASSWORD_AUTH", "ALLOW_REFRESH_TOKEN_AUTH"],
        PreventUserExistenceErrors="ENABLED", EnableTokenRevocation=True,
        AccessTokenValidity=1, IdTokenValidity=1, RefreshTokenValidity=30,
        TokenValidityUnits={"AccessToken": "hours", "IdToken": "hours", "RefreshToken": "days"},
        ReadAttributes=["email", "name", "email_verified"], WriteAttributes=["email", "name"],
    )["UserPoolClient"]
    log(f"   created: {c['ClientId']}")
    return c["ClientId"]


def ensure_authorizer(pool_id, client_id):
    log("== 3/4 JWT authorizer on the API (created, not attached to routes yet)")
    api = next((a for a in apigw.get_apis()["Items"] if a["Name"] == API_NAME), None)
    if not api:
        raise SystemExit(f"API {API_NAME} not found")
    issuer = f"https://cognito-idp.{REGION}.amazonaws.com/{pool_id}"
    for a in apigw.get_authorizers(ApiId=api["ApiId"])["Items"]:
        if a["Name"] == AUTH_NAME:
            apigw.update_authorizer(ApiId=api["ApiId"], AuthorizerId=a["AuthorizerId"],
                                    JwtConfiguration={"Audience": [client_id], "Issuer": issuer})
            log(f"   exists: {a['AuthorizerId']}")
            return api["ApiId"], a["AuthorizerId"], issuer
    a = apigw.create_authorizer(ApiId=api["ApiId"], Name=AUTH_NAME, AuthorizerType="JWT",
                                IdentitySource=["$request.header.Authorization"],
                                JwtConfiguration={"Audience": [client_id], "Issuer": issuer})
    log(f"   created: {a['AuthorizerId']}")
    return api["ApiId"], a["AuthorizerId"], issuer


def claims(jwt):
    part = jwt.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def test_user(pool_id, client_id, email):
    log(f"== 4/4 Test user {email}")
    pw = getpass.getpass("   Choose a password for this test user (8+ chars, upper, lower, number): ")
    try:
        idp.admin_create_user(UserPoolId=pool_id, Username=email, MessageAction="SUPPRESS",
                              UserAttributes=[{"Name": "email", "Value": email},
                                              {"Name": "email_verified", "Value": "true"}])
    except ClientError as e:
        if e.response["Error"]["Code"] != "UsernameExistsException":
            raise
    idp.admin_set_user_password(UserPoolId=pool_id, Username=email, Password=pw, Permanent=True)
    r = idp.initiate_auth(ClientId=client_id, AuthFlow="USER_PASSWORD_AUTH",
                          AuthParameters={"USERNAME": email, "PASSWORD": pw})["AuthenticationResult"]
    c = claims(r["IdToken"])
    log(f"   sign-in OK  ->  user id (sub) = {c['sub']}   email = {c.get('email')}")
    log("   (tokens are not printed or saved)")
    return c["sub"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-user", help="e-mail of a test user to create (password is asked, hidden)")
    a = ap.parse_args()
    pool_id = ensure_pool()
    client_id = ensure_client(pool_id)
    api_id, auth_id, issuer = ensure_authorizer(pool_id, client_id)
    cfg = {"region": REGION, "userPoolId": pool_id, "userPoolClientId": client_id, "issuer": issuer,
           "apiId": api_id, "authorizerId": auth_id,
           "apiUrl": f"https://{api_id}.execute-api.{REGION}.amazonaws.com"}
    if a.test_user:
        cfg["testUserSub"] = test_user(pool_id, client_id, a.test_user)
    Path("cognito_config.json").write_text(json.dumps(cfg, indent=2))
    log("\nSaved cognito_config.json:\n" + json.dumps(cfg, indent=2))
    log("\nAPI is still OPEN (phase 1). Next: update the Lambdas to use the token's user id, then attach the authorizer.")
