"""
Career Copilot - Monitoring (card 5.3): CloudWatch dashboard + alarms (email) + weekly drift check.

Creates / updates in us-east-1:
  1. SNS topic  career-copilot-alerts  (+ e-mail subscription if --email is given; confirm the e-mail AWS sends you)
  2. Alarms     every career-copilot-* Lambda (errors, throttles), the HTTP API (5xx, latency),
                every career-copilot-* SageMaker endpoint (5xx, latency), the DynamoDB table (throttles),
                drift metrics (PSI > 0.25)
  3. Dashboard  CareerCopilot  (API, Lambda, SageMaker, DynamoDB, Drift)
  4. Drift check Lambda  career-copilot-drift-check  + weekly EventBridge schedule
     Why not SageMaker Model Monitor? It needs endpoint data capture, which Serverless Inference does not
     support. So we compare the saved analyses (DynamoDB) with the EgyTech 2024 training data instead:
       - PSI (Population Stability Index) of experience level and years-of-experience buckets
       - median predicted salary vs. training median
     PSI < 0.1 stable · 0.1-0.25 moderate shift · > 0.25 major shift (alarm)

Run in AWS CloudShell:
    python3 monitoring_setup.py --email you@example.com
    python3 monitoring_setup.py --email you@example.com --table UserResults   # if auto-detect picks the wrong table
"""
import argparse
import io
import json
import time
import zipfile

import boto3
from botocore.exceptions import ClientError

REGION = "us-east-1"
PREFIX = "career-copilot"
API_NAME = "career-copilot-api"
TOPIC = "career-copilot-alerts"
DASHBOARD = "CareerCopilot"
DRIFT_FN = "career-copilot-drift-check"
DRIFT_ROLE = "career-copilot-drift-role"
DRIFT_NS = "CareerCopilot/Drift"

# Training data distribution (EgyTech 2024, n = 2,125) - used as the drift baseline
BASELINE = {
    "level": {"Junior": 0.4066, "Mid": 0.2927, "Senior": 0.216, "Lead / Staff": 0.0551, "Manager+": 0.0296},
    "years": {"0-1": 0.2889, "1-3": 0.3788, "3-5": 0.1784, "5-8": 0.0936, "8+": 0.0602},
    "median_salary_egp": 24000.0,
}

s = boto3.Session(region_name=REGION)
lam, cw, sns, sm, ddb, apigw, iam, ev, sts = (s.client(x) for x in (
    "lambda", "cloudwatch", "sns", "sagemaker", "dynamodb", "apigatewayv2", "iam", "events", "sts"))
ACCOUNT = sts.get_caller_identity()["Account"]


def log(m):
    print(m, flush=True)


# ------------------------------------------------------------------ discovery
def discover(table_arg):
    log("== 1/6 Finding Career Copilot resources")
    fns = []
    for page in lam.get_paginator("list_functions").paginate():
        fns += [f["FunctionName"] for f in page["Functions"] if f["FunctionName"].startswith(PREFIX)]
    fns = sorted(f for f in fns if f != DRIFT_FN)
    eps = sorted(e["EndpointName"] for e in sm.list_endpoints(NameContains=PREFIX, MaxResults=50)["Endpoints"])
    api = next((a for a in apigw.get_apis()["Items"] if a["Name"] == API_NAME), None)
    api_id = api["ApiId"] if api else None
    tables = ddb.list_tables()["TableNames"]
    table = table_arg or next((t for t in tables if t == "UserResults"), None) \
        or next((t for t in tables if "result" in t.lower() or "career" in t.lower()), None)
    log(f"   Lambdas  : {fns}")
    log(f"   Endpoints: {eps}")
    log(f"   API      : {api_id}")
    log(f"   DynamoDB : {table}   (all tables: {tables})")
    return fns, eps, api_id, table


# ------------------------------------------------------------------ alerts
def ensure_topic(email):
    log("== 2/6 SNS topic for alerts")
    arn = sns.create_topic(Name=TOPIC)["TopicArn"]
    if email:
        subs = sns.list_subscriptions_by_topic(TopicArn=arn)["Subscriptions"]
        if not any(x["Endpoint"] == email for x in subs):
            sns.subscribe(TopicArn=arn, Protocol="email", Endpoint=email)
            log(f"   subscribed {email}  ->  OPEN YOUR E-MAIL AND CLICK 'Confirm subscription'")
        else:
            log(f"   {email} already subscribed")
    else:
        log("   (no --email given: alarms will show in the console but won't e-mail anyone)")
    return arn


def alarm(name, ns, metric, dims, stat, threshold, topic, period=300, evals=1, op="GreaterThanOrEqualToThreshold",
          desc="", extended=None):
    kw = dict(AlarmName=name, AlarmDescription=desc, Namespace=ns, MetricName=metric,
              Dimensions=[{"Name": k, "Value": v} for k, v in dims.items()], Period=period,
              EvaluationPeriods=evals, DatapointsToAlarm=evals, Threshold=threshold, ComparisonOperator=op,
              TreatMissingData="notBreaching", AlarmActions=[topic], OKActions=[topic])
    if extended:
        kw["ExtendedStatistic"] = extended
    else:
        kw["Statistic"] = stat
    cw.put_metric_alarm(**kw)
    return name


def create_alarms(fns, eps, api_id, table, topic):
    log("== 3/6 Alarms")
    made = []
    for fn in fns:
        made.append(alarm(f"{fn}-errors", "AWS/Lambda", "Errors", {"FunctionName": fn}, "Sum", 1, topic,
                          desc=f"{fn} raised an error in the last 5 minutes"))
        made.append(alarm(f"{fn}-throttles", "AWS/Lambda", "Throttles", {"FunctionName": fn}, "Sum", 1, topic,
                          desc=f"{fn} was throttled"))
    if api_id:
        made.append(alarm(f"{PREFIX}-api-5xx", "AWS/ApiGateway", "5xx", {"ApiId": api_id}, "Sum", 1, topic,
                          desc="API returned server errors (5xx)"))
        made.append(alarm(f"{PREFIX}-api-latency-p90", "AWS/ApiGateway", "Latency", {"ApiId": api_id}, None,
                          20000, topic, evals=2, extended="p90",
                          desc="API p90 latency above 20 s for 10 minutes"))
    for ep in eps:
        dims = {"EndpointName": ep, "VariantName": "AllTraffic"}
        made.append(alarm(f"{ep}-5xx", "AWS/SageMaker", "Invocation5XXErrors", dims, "Sum", 1, topic,
                          desc=f"{ep} model errors"))
        made.append(alarm(f"{ep}-latency", "AWS/SageMaker", "ModelLatency", dims, "Average", 3_000_000, topic,
                          evals=2, desc=f"{ep} model latency above 3 s (ModelLatency is in microseconds)"))
    if table:
        for m in ("ReadThrottleEvents", "WriteThrottleEvents"):
            made.append(alarm(f"{PREFIX}-ddb-{m}", "AWS/DynamoDB", m, {"TableName": table}, "Sum", 1, topic,
                              desc=f"DynamoDB {table} {m}"))
    for m in ("PSI_Level", "PSI_Years"):
        made.append(alarm(f"{PREFIX}-drift-{m}", DRIFT_NS, m, {"Model": "salary"}, "Maximum", 0.25, topic,
                          period=86400, op="GreaterThanThreshold",
                          desc=f"Major input drift vs EgyTech training data ({m} > 0.25)"))
    log(f"   {len(made)} alarms created/updated")
    return made


# ------------------------------------------------------------------ dashboard
def create_dashboard(fns, eps, api_id, table):
    log("== 4/6 Dashboard")
    w, y = [], 0

    def add(title, metrics, stat="Sum", width=12, view="timeSeries", period=300):
        nonlocal y
        x = 0 if len(w) % 2 == 0 else 12
        w.append({"type": "metric", "x": x, "y": y, "width": width, "height": 6,
                  "properties": {"title": title, "region": REGION, "metrics": metrics, "stat": stat,
                                 "period": period, "view": view}})
        if x == 12:
            y += 6

    w.append({"type": "text", "x": 0, "y": y, "width": 24, "height": 2, "properties": {"markdown":
              "# Career Copilot - live monitoring\nAPI Gateway · Lambda · SageMaker Serverless · DynamoDB · "
              "weekly salary-model drift (PSI vs EgyTech 2024)"}})
    y += 2
    if api_id:
        add("API requests & errors", [["AWS/ApiGateway", "Count", "ApiId", api_id],
                                      [".", "4xx", ".", "."], [".", "5xx", ".", "."]])
        add("API latency (ms)", [["AWS/ApiGateway", "Latency", "ApiId", api_id, {"stat": "p50"}],
                                 ["...", {"stat": "p90"}]], stat="p90")
    add("Lambda invocations", [["AWS/Lambda", "Invocations", "FunctionName", f] for f in fns])
    add("Lambda errors", [["AWS/Lambda", "Errors", "FunctionName", f] for f in fns])
    add("Lambda duration p90 (ms)", [["AWS/Lambda", "Duration", "FunctionName", f] for f in fns], stat="p90")
    if eps:
        add("SageMaker invocations", [["AWS/SageMaker", "Invocations", "EndpointName", e, "VariantName", "AllTraffic"]
                                      for e in eps])
        add("SageMaker model latency (µs)", [["AWS/SageMaker", "ModelLatency", "EndpointName", e, "VariantName",
                                              "AllTraffic"] for e in eps], stat="Average")
        add("SageMaker 5xx errors", [["AWS/SageMaker", "Invocation5XXErrors", "EndpointName", e, "VariantName",
                                      "AllTraffic"] for e in eps])
    if table:
        add(f"DynamoDB {table} capacity", [["AWS/DynamoDB", "ConsumedReadCapacityUnits", "TableName", table],
                                           [".", "ConsumedWriteCapacityUnits", ".", "."]])
    add("Drift (PSI) - >0.25 = major shift", [[DRIFT_NS, "PSI_Level", "Model", "salary"],
                                              [".", "PSI_Years", ".", "."]], stat="Maximum", period=86400)
    add("Drift - predicted median / training median", [[DRIFT_NS, "MedianPredictionRatio", "Model", "salary"],
                                                       [".", "SampleSize", ".", "."]], stat="Maximum", period=86400)
    cw.put_dashboard(DashboardName=DASHBOARD, DashboardBody=json.dumps({"widgets": w}))
    url = f"https://{REGION}.console.aws.amazon.com/cloudwatch/home?region={REGION}#dashboards/dashboard/{DASHBOARD}"
    log(f"   {url}")
    return url


# ------------------------------------------------------------------ drift check
DRIFT_CODE = r'''
import json, math, os
from datetime import datetime, timedelta, timezone
import boto3

TABLE = os.environ["TABLE"]
BASE = json.loads(os.environ["BASELINE"])
NS = os.environ.get("NAMESPACE", "CareerCopilot/Drift")
table = boto3.resource("dynamodb").Table(TABLE)
cw = boto3.client("cloudwatch")


def years_bucket(y):
    y = float(y)
    return "0-1" if y <= 1 else "1-3" if y <= 3 else "3-5" if y <= 5 else "5-8" if y <= 8 else "8+"


def psi(base, counts):
    n = sum(counts.values())
    if not n:
        return 0.0
    total, eps = 0.0, 1e-4
    for k in set(base) | set(counts):
        b = max(base.get(k, 0.0), eps)
        c = max(counts.get(k, 0) / n, eps)
        total += (c - b) * math.log(c / b)
    return round(total, 4)


def lambda_handler(event, context):
    days = int((event or {}).get("days", 7)) if isinstance(event, dict) else 7
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    levels, years, salaries = {}, {}, []
    kw = {"ProjectionExpression": "#s, #t", "ExpressionAttributeNames": {"#s": "salary", "#t": "timestamp"}}
    while True:
        page = table.scan(**kw)
        for it in page.get("Items", []):
            if str(it.get("timestamp", "")) < since:
                continue
            sal = it.get("salary") or {}
            used = sal.get("inputs_used") or {}
            if used.get("level"):
                levels[used["level"]] = levels.get(used["level"], 0) + 1
            if used.get("years") is not None:
                b = years_bucket(used["years"])
                years[b] = years.get(b, 0) + 1
            if sal.get("salary_typical"):
                salaries.append(float(sal["salary_typical"]))
        if "LastEvaluatedKey" not in page:
            break
        kw["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    n = sum(levels.values())
    salaries.sort()
    median = salaries[len(salaries) // 2] if salaries else 0.0
    result = {"days": days, "sample_size": n,
              "psi_level": psi(BASE["level"], levels), "psi_years": psi(BASE["years"], years),
              "median_prediction_ratio": round(median / BASE["median_salary_egp"], 3) if median else None,
              "levels": levels, "years": years}
    if n < 10:
        result["status"] = "not enough data yet (need at least 10 analyses in the window)"
    else:
        worst = max(result["psi_level"], result["psi_years"])
        result["status"] = "stable" if worst < 0.1 else "moderate shift" if worst <= 0.25 else "MAJOR SHIFT"
    dims = [{"Name": "Model", "Value": "salary"}]
    data = [{"MetricName": "SampleSize", "Dimensions": dims, "Value": n, "Unit": "Count"}]
    if n >= 10:
        data += [{"MetricName": "PSI_Level", "Dimensions": dims, "Value": result["psi_level"]},
                 {"MetricName": "PSI_Years", "Dimensions": dims, "Value": result["psi_years"]}]
        if result["median_prediction_ratio"]:
            data.append({"MetricName": "MedianPredictionRatio", "Dimensions": dims,
                         "Value": result["median_prediction_ratio"]})
    cw.put_metric_data(Namespace=NS, MetricData=data)
    print(json.dumps(result))
    return result
'''


def create_drift_check(table):
    log("== 5/6 Weekly drift check (replaces Model Monitor for serverless endpoints)")
    if not table:
        log("   !! no DynamoDB table found - skipped. Re-run with --table <name>")
        return None
    trust = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow",
             "Principal": {"Service": "lambda.amazonaws.com"}, "Action": "sts:AssumeRole"}]}
    policy = {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": "dynamodb:Scan", "Resource": f"arn:aws:dynamodb:{REGION}:{ACCOUNT}:table/{table}"},
        {"Effect": "Allow", "Action": "cloudwatch:PutMetricData", "Resource": "*",
         "Condition": {"StringEquals": {"cloudwatch:namespace": DRIFT_NS}}}]}
    new = False
    try:
        role = iam.get_role(RoleName=DRIFT_ROLE)
    except ClientError:
        role = iam.create_role(RoleName=DRIFT_ROLE, AssumeRolePolicyDocument=json.dumps(trust))
        iam.attach_role_policy(RoleName=DRIFT_ROLE,
                               PolicyArn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole")
        new = True
    iam.put_role_policy(RoleName=DRIFT_ROLE, PolicyName="drift-check", PolicyDocument=json.dumps(policy))
    if new:
        log("   waiting 15s for the new role...")
        time.sleep(15)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("lambda_function.py", DRIFT_CODE)
    env = {"Variables": {"TABLE": table, "BASELINE": json.dumps(BASELINE), "NAMESPACE": DRIFT_NS}}
    try:
        lam.get_function(FunctionName=DRIFT_FN)
        lam.update_function_code(FunctionName=DRIFT_FN, ZipFile=buf.getvalue())
        lam.get_waiter("function_updated_v2").wait(FunctionName=DRIFT_FN)
        lam.update_function_configuration(FunctionName=DRIFT_FN, Environment=env, Timeout=60)
    except ClientError:
        lam.create_function(FunctionName=DRIFT_FN, Runtime="python3.12", Role=role["Role"]["Arn"],
                            Handler="lambda_function.lambda_handler", Code={"ZipFile": buf.getvalue()},
                            Timeout=60, MemorySize=256, Environment=env,
                            Description="Weekly input/prediction drift check vs EgyTech 2024 baseline")
    lam.get_waiter("function_active_v2").wait(FunctionName=DRIFT_FN)
    lam.get_waiter("function_updated_v2").wait(FunctionName=DRIFT_FN)
    fn_arn = lam.get_function(FunctionName=DRIFT_FN)["Configuration"]["FunctionArn"]

    rule_arn = ev.put_rule(Name=f"{DRIFT_FN}-weekly", ScheduleExpression="rate(7 days)", State="ENABLED",
                           Description="Career Copilot weekly drift check")["RuleArn"]
    ev.put_targets(Rule=f"{DRIFT_FN}-weekly", Targets=[{"Id": "drift", "Arn": fn_arn}])
    try:
        lam.add_permission(FunctionName=DRIFT_FN, StatementId="events-weekly", Action="lambda:InvokeFunction",
                           Principal="events.amazonaws.com", SourceArn=rule_arn)
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceConflictException":
            raise
    log(f"   {DRIFT_FN} scheduled every 7 days")
    return fn_arn


def run_drift_now():
    log("== 6/6 Running the drift check once now (last 30 days)")
    r = lam.invoke(FunctionName=DRIFT_FN, Payload=json.dumps({"days": 30}).encode())
    out = json.loads(r["Payload"].read() or b"{}")
    if r.get("FunctionError"):
        log(f"   !! drift check error: {out}")
        return
    log(f"   analyses: {out.get('sample_size')} | PSI level {out.get('psi_level')} | "
        f"PSI years {out.get('psi_years')} | median ratio {out.get('median_prediction_ratio')}")
    log(f"   status  : {out.get('status')}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", help="where alarm e-mails go (you must confirm the subscription e-mail)")
    ap.add_argument("--table", help="DynamoDB table with saved analyses (auto-detected if omitted)")
    a = ap.parse_args()
    log(f"Account {ACCOUNT} | region {REGION}")
    fns, eps, api_id, table = discover(a.table)
    topic = ensure_topic(a.email)
    create_alarms(fns, eps, api_id, table, topic)
    url = create_dashboard(fns, eps, api_id, table)
    if create_drift_check(table):
        run_drift_now()
    log(f"\nDONE. Dashboard: {url}")
