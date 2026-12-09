import json
import os
from datetime import datetime, timezone
from decimal import Decimal
import boto3

dynamodb = boto3.resource("dynamodb")
s3 = boto3.client("s3")

RESULTS_TABLE = os.environ.get("RESULTS_TABLE", "UserResults")
MONITOR_BUCKET = os.environ.get("MONITOR_BUCKET", "career-copilot-monitor-405517818423")
BASELINE_KEY = "baseline/baseline_stats.json"
THRESHOLD_PCT = float(os.environ.get("DRIFT_THRESHOLD_PCT", "25.0"))


def to_float(val):
    if isinstance(val, Decimal):
        return float(val)
    return float(val) if val is not None else None


def compute_current_stats(items):
    scores, salaries, cv_lengths = [], [], []
    for it in items:
        match = it.get("match") or {}
        if match.get("match_score") is not None:
            scores.append(to_float(match["match_score"]))
        salary = it.get("salary") or {}
        if salary.get("salary_typical") is not None:
            salaries.append(to_float(salary["salary_typical"]))
        cv_sum = ((it.get("copilot_input") or {}).get("cv_summary") or "")
        if cv_sum:
            cv_lengths.append(len(cv_sum))

    return {
        "sample_count": len(items),
        "avg_match_score": round(sum(scores) / len(scores), 2) if scores else None,
        "avg_salary_typical": round(sum(salaries) / len(salaries), 2) if salaries else None,
        "avg_cv_summary_len": round(sum(cv_lengths) / len(cv_lengths), 2) if cv_lengths else None,
    }


def pct_diff(curr, base):
    if curr is None or base in (None, 0):
        return None
    return round(abs(curr - base) / abs(base) * 100.0, 2)


def lambda_handler(event, context):
    set_baseline = bool((event or {}).get("set_baseline"))

    table = dynamodb.Table(RESULTS_TABLE)
    items, scan_kwargs = [], {}
    while True:
        resp = table.scan(**scan_kwargs)
        items.extend(resp.get("Items", []))
        if "LastEvaluatedKey" not in resp:
            break
        scan_kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]

    current = compute_current_stats(items)

    baseline_exists, baseline = False, None
    try:
        obj = s3.get_object(Bucket=MONITOR_BUCKET, Key=BASELINE_KEY)
        baseline = json.loads(obj["Body"].read().decode("utf-8"))
        baseline_exists = True
    except Exception:
        baseline_exists = False

    if set_baseline or not baseline_exists:
        baseline = {"created_at": datetime.now(timezone.utc).isoformat(), "stats": current}
        s3.put_object(
            Bucket=MONITOR_BUCKET,
            Key=BASELINE_KEY,
            Body=json.dumps(baseline, indent=2).encode("utf-8"),
            ContentType="application/json",
        )
        return {"statusCode": 200, "body": json.dumps({"action": "baseline_saved", "baseline": baseline})}

    base_stats = baseline.get("stats") or {}
    diffs = {
        "match_score_drift_pct": pct_diff(current["avg_match_score"], base_stats.get("avg_match_score")),
        "salary_typical_drift_pct": pct_diff(current["avg_salary_typical"], base_stats.get("avg_salary_typical")),
        "cv_summary_len_drift_pct": pct_diff(current["avg_cv_summary_len"], base_stats.get("avg_cv_summary_len")),
    }
    alerts = [k for k, v in diffs.items() if v is not None and v > THRESHOLD_PCT]

    report = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "threshold_pct": THRESHOLD_PCT,
        "drift_detected": len(alerts) > 0,
        "alerts": alerts,
        "current_stats": current,
        "baseline_stats": base_stats,
        "drift_percentages": diffs,
    }

    report_key = f"reports/drift_report_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
    s3.put_object(
        Bucket=MONITOR_BUCKET,
        Key=report_key,
        Body=json.dumps(report, indent=2).encode("utf-8"),
        ContentType="application/json",
    )
    return {"statusCode": 200, "body": json.dumps({"report_key": report_key, "report": report})}