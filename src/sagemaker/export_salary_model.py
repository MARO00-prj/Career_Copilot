"""
Export the trained salary model (salary_model.pkl, scikit-learn Pipeline) to a small JSON file.

Why: SageMaker's scikit-learn containers ship an older scikit-learn than the one used for
training (1.8), and pickles are not safe across versions. A Linear Regression is just
one-hot columns + coefficients, so we store those numbers in JSON and the endpoint
only needs numpy. Predictions are identical (checked below).

Run on your PC (where scikit-learn is installed):
    python export_salary_model.py ../Data_Preprocessed/models/salary_model.pkl salary/salary_model.json
"""
import json
import sys

import joblib
import numpy as np
import pandas as pd

src = sys.argv[1] if len(sys.argv) > 1 else "../Data_Preprocessed/models/salary_model.pkl"
dst = sys.argv[2] if len(sys.argv) > 2 else "salary/salary_model.json"

b = joblib.load(src)
pipe = b["model"]
pre, lr = pipe.named_steps["prep"], pipe.named_steps["model"]
ohe = pre.named_transformers_["cat"]
cat_cols = list(pre.transformers_[0][2])
num_cols = list(pre.transformers_[1][2])

export = {
    "model_name": b["model_name"],
    "target": b["target"],
    "data_source": b["data_source"],
    "test_scores": b["test_scores"],
    "range_ratios": list(b["range_ratios"]),
    "top_languages": b["top_languages"],
    "categorical_features": cat_cols,
    "categories": {c: [str(v) for v in cats] for c, cats in zip(cat_cols, ohe.categories_)},
    "numeric_features": num_cols,
    "intercept": float(lr.intercept_),
    "coef": [float(x) for x in lr.coef_],
}
with open(dst, "w", encoding="utf-8") as f:
    json.dump(export, f, indent=1)

# ---- check: JSON math == sklearn pipeline ----
def json_predict(row):
    x = []
    for c in cat_cols:
        x += [1.0 if str(row[c]) == v else 0.0 for v in export["categories"][c]]
    x += [float(row[c]) for c in num_cols]
    return float(np.exp(export["intercept"] + np.dot(export["coef"], x)))

rng = np.random.default_rng(0)
max_diff = 0.0
for _ in range(200):
    row = {c: rng.choice(export["categories"][c]) for c in cat_cols}
    row["log_years"] = float(np.log1p(rng.uniform(0, 15)))
    row["n_languages"] = int(rng.integers(0, 5))
    for lang in b["top_languages"]:
        row[f"lang_{lang}"] = int(rng.integers(0, 2))
    a = float(np.exp(pipe.predict(pd.DataFrame([row])[b["features"]]))[0])
    max_diff = max(max_diff, abs(a - json_predict(row)) / a)
print(f"Saved {dst}  |  max relative difference vs sklearn on 200 random rows: {max_diff:.2e}")
