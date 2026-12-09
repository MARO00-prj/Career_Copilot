"""
Step 3 - Train & evaluate the Salary Predictor (XGBoost).

Reads  : data/processed/salary_train.csv, salary_test.csv
Saves  : models/salary_model.pkl          (best model + everything needed to use it)
         reports/model_results.csv        (all experiments)
         reports/07_model_comparison.png
         reports/08_predicted_vs_actual.png
         reports/09_feature_importance.png
         reports/model_summary.txt

How models are compared (no peeking at the test set):
  1. Every candidate is scored with 5-fold cross-validation on the 96 Egypt TRAIN rows
     (Kaggle rows are always kept in training, never used for scoring).
  2. The candidate with the lowest CV error is picked.
  3. Only then is it scored ONCE on the 24 Egypt TEST rows.

Install once:  pip install xgboost joblib scikit-learn pandas matplotlib
"""
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error, r2_score
from sklearn.model_selection import StratifiedKFold
from xgboost import XGBRegressor

# =========================
# 1. PATHS & SETTINGS
# =========================
BASE_DIR = Path(__file__).resolve().parent
PROC_DIR = BASE_DIR / "data" / "processed"
REPORT_DIR = BASE_DIR / "reports"
MODEL_DIR = BASE_DIR / "models"
REPORT_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR.mkdir(parents=True, exist_ok=True)

RANDOM_STATE = 42
N_FOLDS = 5

SKILL_COLS = [
    "aws", "airflow", "ci_cd", "data_visualization", "deep_learning", "django", "docker",
    "excel", "fastapi", "generative_ai", "git", "kubernetes", "llms", "linux", "mlops",
    "mlflow", "machine_learning", "mongodb", "nlp", "numpy", "pandas", "postgresql",
    "power_bi", "pytorch", "python", "rest_api", "sql", "scikit-learn", "spark",
    "statistics", "tableau", "tensorflow", "dbt",
]
CAT_COLS = ["job_title", "experience_level", "company_size", "location", "work_arrangement"]
NUM_COLS = ["years_of_experience"]
TARGET = "salary_avg"

XGB_PARAMS = dict(
    n_estimators=400,
    learning_rate=0.05,
    max_depth=5,
    min_child_weight=3,
    subsample=0.8,
    colsample_bytree=0.8,
    reg_lambda=1.0,
    random_state=RANDOM_STATE,
    n_jobs=-1,
)

EGYPT_COLOR, KAGGLE_COLOR, GREY = "#257de0", "#f47230", "#9a9a9a"
plt.rcParams.update({
    "figure.dpi": 110, "savefig.dpi": 150, "font.size": 10,
    "axes.titlesize": 12, "axes.titleweight": "bold",
    "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#bbbbbb",
    "axes.grid": True, "grid.color": "#e6e6e6", "axes.axisbelow": True, "legend.frameon": False,
})

summary_lines = []


def log(line=""):
    print(line)
    summary_lines.append(line)


# =========================
# 2. LOAD DATA
# =========================
train = pd.read_csv(PROC_DIR / "salary_train.csv")
test = pd.read_csv(PROC_DIR / "salary_test.csv")
eg_train = train[train["source"] == "egypt_primary"].reset_index(drop=True)
kaggle = train[train["source"] == "kaggle_scaled"].reset_index(drop=True)


def mark_clipped(kaggle_df, egypt_ref):
    """Flag Kaggle rows that step 1 clipped to [eg_min*0.70, eg_max*1.30] (rounded to 500)."""
    b = egypt_ref.groupby(["job_title", "experience_level"])[TARGET].agg(["min", "max"]).reset_index()
    b["low"] = np.round(b["min"] * 0.70 / 500) * 500
    b["high"] = np.round(b["max"] * 1.30 / 500) * 500
    k = kaggle_df.merge(b[["job_title", "experience_level", "low", "high"]],
                        on=["job_title", "experience_level"], how="left")
    return ((k[TARGET] <= k["low"]) | (k[TARGET] >= k["high"])).values


kaggle["is_clipped"] = mark_clipped(kaggle, eg_train)

# Salary range = average * typical (min/avg) and (max/avg) ratio seen in Egypt
MIN_RATIO = float((eg_train["salary_min"] / eg_train[TARGET]).median())
MAX_RATIO = float((eg_train["salary_max"] / eg_train[TARGET]).median())

# =========================
# 3. FEATURES (one-hot encoding with a FIXED column list, reused at prediction time)
# =========================
CATEGORY_VALUES = {c: sorted(pd.concat([train[c], test[c]]).astype(str).unique()) for c in CAT_COLS}


def make_features(df, use_skills=True, use_years=True):
    X = pd.DataFrame(index=df.index)
    if use_years:
        X["years_of_experience"] = df["years_of_experience"].astype(float)
    for c in CAT_COLS:
        for v in CATEGORY_VALUES[c]:
            X[f"{c}={v}"] = (df[c].astype(str) == v).astype(int)
    if use_skills:
        for s in SKILL_COLS:
            X[s] = df[s].astype(int)
    return X


FEATURE_COLUMNS = list(make_features(train.head(1)).columns)

# =========================
# 4. CANDIDATE MODELS
# =========================
# Each candidate is a function: fit(train_egypt, kaggle_rows) -> predict(df)


def baseline_title_level(eg_fit, _kg):
    """Median Egypt salary for the same job title + level."""
    med = eg_fit.groupby(["job_title", "experience_level"])[TARGET].median()
    overall = eg_fit.groupby("experience_level")[TARGET].median()

    def predict(df):
        keys = list(zip(df["job_title"], df["experience_level"]))
        return np.array([med.get(k, overall[k[1]]) for k in keys], dtype=float)
    return predict


def baseline_title_level_location(eg_fit, kg):
    """Baseline above, adjusted by the average % effect of the location in Egypt."""
    base_pred = baseline_title_level(eg_fit, kg)
    ratio = eg_fit[TARGET] / base_pred(eg_fit)
    loc_effect = ratio.groupby(eg_fit["location"]).mean()

    def predict(df):
        return base_pred(df) * df["location"].map(loc_effect).fillna(1.0).values
    return predict


def xgb_model(egypt_weight, drop_clipped, use_kaggle=True, use_skills=True, use_years=True):
    def fit(eg_fit, kg):
        parts = [eg_fit.assign(w=egypt_weight)]
        if use_kaggle:
            k = kg[~kg["is_clipped"]] if drop_clipped else kg
            parts.append(k.assign(w=1.0))
        d = pd.concat(parts, ignore_index=True)
        model = XGBRegressor(**XGB_PARAMS)
        # Train on log(salary): errors become relative (%), which suits salaries better
        model.fit(make_features(d, use_skills, use_years), np.log(d[TARGET]), sample_weight=d["w"])

        def predict(df):
            return np.exp(model.predict(make_features(df, use_skills, use_years)))
        predict.model = model
        predict.use_skills = use_skills
        return predict
    return fit


CANDIDATES = {
    "Baseline: title+level median": baseline_title_level,
    "Baseline: title+level+location": baseline_title_level_location,
    "XGB Egypt only": xgb_model(1.0, False, use_kaggle=False),
    "XGB + Kaggle (w=1)": xgb_model(1.0, False),
    "XGB + Kaggle (w=15)": xgb_model(15.0, False),
    "XGB + Kaggle (w=50)": xgb_model(50.0, False),
    "XGB + Kaggle (w=200)": xgb_model(200.0, False),
    "XGB + Kaggle no-clipped (w=15)": xgb_model(15.0, True),
    "XGB + Kaggle no-clipped (w=50)": xgb_model(50.0, True),
    "XGB + Kaggle no-clipped (w=200)": xgb_model(200.0, True),
    "XGB Egypt only, no skills": xgb_model(1.0, False, use_kaggle=False, use_skills=False),
    "XGB + Kaggle no-clipped (w=50), no skills": xgb_model(50.0, True, use_skills=False),
    "XGB Egypt only, no skills, no years": xgb_model(1.0, False, use_kaggle=False, use_skills=False, use_years=False),
}


YEARS_RANGE = {"Junior": (0, 2), "Mid": (2, 5), "Senior": (5, 12)}


def realistic_skills(df, seed):
    """Make test rows look like real CVs:
    - skills: keep a random half of the template skills and add 2 random other skills
    - years : any value inside the level's range (the Egypt data only has 1.5 / 3.5 / 6.5)"""
    rng = np.random.default_rng(seed)
    d = df.copy()
    d["years_of_experience"] = [
        round(rng.uniform(*YEARS_RANGE[lvl]) * 2) / 2 for lvl in d["experience_level"]]
    for i in d.index:
        have = [s for s in SKILL_COLS if d.at[i, s] == 1]
        keep = list(rng.choice(have, size=max(2, len(have) // 2), replace=False)) if have else []
        extra = list(rng.choice([s for s in SKILL_COLS if s not in keep], 2, replace=False))
        for s in SKILL_COLS:
            d.at[i, s] = int(s in keep or s in extra)
    return d


def metrics(y_true, y_pred):
    return {
        "MAE_EGP": mean_absolute_error(y_true, y_pred),
        "MAPE_%": mean_absolute_percentage_error(y_true, y_pred) * 100,
        "R2": r2_score(y_true, y_pred),
    }


# =========================
# 5. CROSS-VALIDATION ON EGYPT TRAIN ROWS (model selection)
# =========================
log("=" * 70)
log("CAREER COPILOT - STEP 3 SALARY MODEL")
log("=" * 70)
log(f"Train: {len(eg_train)} Egypt + {len(kaggle)} Kaggle ({kaggle['is_clipped'].sum()} clipped) | "
    f"Test: {len(test)} Egypt")
log(f"Salary range ratios (from Egypt): min = avg x {MIN_RATIO:.3f}, max = avg x {MAX_RATIO:.3f}")
log(f"\n[1] {N_FOLDS}-fold cross-validation on the {len(eg_train)} Egypt train rows ...")
log("    Each model is scored twice: with the dataset's template inputs, and with 'realistic' inputs")
log("    (half the skills + 2 random ones, any years inside the level's range). Selection = average of both.")

skf = StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=RANDOM_STATE)
strat = eg_train["job_title"]  # every fold sees every job title
rows = []
for name, fit in CANDIDATES.items():
    fold_scores, real_scores = [], []
    for f, (tr_idx, va_idx) in enumerate(skf.split(eg_train, strat)):
        eg_fit, eg_val = eg_train.iloc[tr_idx], eg_train.iloc[va_idx]
        predict = fit(eg_fit, kaggle)
        fold_scores.append(metrics(eg_val[TARGET], predict(eg_val)))
        real_scores.append(metrics(eg_val[TARGET], predict(realistic_skills(eg_val, seed=f))))
    cv, cvr = pd.DataFrame(fold_scores).mean(), pd.DataFrame(real_scores).mean()
    rows.append({"model": name, "CV_MAE_EGP": cv["MAE_EGP"], "CV_MAPE_%": cv["MAPE_%"],
                 "CV_REALISTIC_MAPE_%": cvr["MAPE_%"],
                 "SELECTION_SCORE_%": (cv["MAPE_%"] + cvr["MAPE_%"]) / 2})
    print(f"  {name:<44} CV MAPE = {cv['MAPE_%']:5.2f}% | realistic inputs = {cvr['MAPE_%']:5.2f}%")

results = pd.DataFrame(rows)

# =========================
# 6. FINAL TEST (every model is trained on ALL train rows, scored once on the 24 test rows)
# =========================
log("\n[2] Final test on the 24 hidden Egypt rows ...")
fitted = {}
test_preds = {}
for name, fit in CANDIDATES.items():
    predict = fit(eg_train, kaggle)
    fitted[name] = predict
    test_preds[name] = predict(test)
    m = metrics(test[TARGET], test_preds[name])
    mr = pd.DataFrame([metrics(test[TARGET], predict(realistic_skills(test, seed=100 + k))) for k in range(5)]).mean()
    results.loc[results["model"] == name, ["TEST_MAE_EGP", "TEST_MAPE_%", "TEST_REALISTIC_MAPE_%"]] = [
        m["MAE_EGP"], m["MAPE_%"], mr["MAPE_%"]]

results = results.sort_values("SELECTION_SCORE_%").reset_index(drop=True)
results.round(3).to_csv(REPORT_DIR / "model_results.csv", index=False)

pd.set_option("display.width", 200)
log(results.round({"CV_MAE_EGP": 0, "CV_MAPE_%": 2, "CV_REALISTIC_MAPE_%": 2, "SELECTION_SCORE_%": 2,
                   "TEST_MAE_EGP": 0, "TEST_MAPE_%": 2, "TEST_REALISTIC_MAPE_%": 2}).to_string(index=False))

best_xgb = results[results["model"].str.startswith("XGB")].iloc[0]["model"]
best_base = results[results["model"].str.startswith("Baseline")].iloc[0]["model"]
best_overall = results.iloc[0]["model"]
log(f"\n  Best by selection score overall : {best_overall}")
log(f"  Best XGBoost       : {best_xgb}")
log(f"  Best baseline      : {best_base}")
b = results.set_index("model")
log(f"  TEST MAPE  -> {best_xgb}: {b.loc[best_xgb, 'TEST_MAPE_%']:.2f}% | {best_base}: {b.loc[best_base, 'TEST_MAPE_%']:.2f}%")
log(f"  TEST MAPE with realistic inputs -> {best_xgb}: {b.loc[best_xgb, 'TEST_REALISTIC_MAPE_%']:.2f}% | "
    f"{best_base}: {b.loc[best_base, 'TEST_REALISTIC_MAPE_%']:.2f}%")

# =========================
# 7. SAVE THE MODEL (best XGBoost, the model the architecture calls for)
# =========================
final_predict = fitted[best_xgb]
bundle = {
    "model": final_predict.model,
    "model_name": best_xgb,
    "feature_columns": list(final_predict.model.get_booster().feature_names),
    "category_values": CATEGORY_VALUES,
    "skill_columns": SKILL_COLS,
    "use_skills": final_predict.use_skills,
    "use_years": "years_of_experience" in final_predict.model.get_booster().feature_names,
    "target_is_log": True,
    "min_ratio": MIN_RATIO,
    "max_ratio": MAX_RATIO,
    "test_mae_egp": float(b.loc[best_xgb, "TEST_MAE_EGP"]),
    "test_mape_pct": float(b.loc[best_xgb, "TEST_MAPE_%"]),
    "test_realistic_mape_pct": float(b.loc[best_xgb, "TEST_REALISTIC_MAPE_%"]),
}
joblib.dump(bundle, MODEL_DIR / "salary_model.pkl")
log(f"\n[3] Saved model: {MODEL_DIR / 'salary_model.pkl'}")


def predict_salary(bundle, job_title, experience_level, years_of_experience,
                   company_size, location, work_arrangement, skills):
    """Example of how the backend (Lambda / SageMaker) will call the model."""
    row = {"job_title": job_title, "experience_level": experience_level,
           "years_of_experience": years_of_experience, "company_size": company_size,
           "location": location, "work_arrangement": work_arrangement}
    for s in bundle["skill_columns"]:
        row[s] = int(s in skills)
    df = pd.DataFrame([row])
    X = pd.DataFrame(0, index=[0], columns=bundle["feature_columns"])
    if "years_of_experience" in X.columns:
        X["years_of_experience"] = float(years_of_experience)
    for c in CAT_COLS:
        col = f"{c}={df.at[0, c]}"
        if col in X.columns:
            X[col] = 1
    for s in bundle["skill_columns"]:
        if s in X.columns:
            X[s] = df.at[0, s]
    avg = float(np.exp(bundle["model"].predict(X))[0])
    r = lambda v: int(round(v / 500) * 500)
    return {"salary_min": r(avg * bundle["min_ratio"]), "salary_avg": r(avg), "salary_max": r(avg * bundle["max_ratio"])}


example = predict_salary(bundle, "Data Scientist", "Junior", 1.5, "Large", "Cairo", "Hybrid",
                         ["python", "sql", "pandas", "numpy", "scikit-learn", "machine_learning", "statistics"])
log(f"  Example -> Junior Data Scientist, Cairo, Hybrid, Large: {example}")
for args in [("Machine Learning Engineer", "Mid", 3.0, "Large", "Cairo", "Hybrid"),
             ("Data Analyst", "Senior", 10.0, "Medium", "Alexandria", "On-site")]:
    log(f"  Example -> {args[1]} {args[0]}, {args[2]} yrs, {args[4]}: {predict_salary(bundle, *args, skills=[])}")

# =========================
# 8. CHARTS
# =========================
# 07: model comparison (test error with template skills vs realistic CV skills)
fig, ax = plt.subplots(figsize=(11, 6.5))
order = results.sort_values("SELECTION_SCORE_%", ascending=False).reset_index(drop=True)
yy = np.arange(len(order))
ax.barh(yy + 0.2, order["TEST_MAPE_%"], height=0.4, color=EGYPT_COLOR, edgecolor="white", linewidth=1,
        label="Template inputs (same as the dataset)")
ax.barh(yy - 0.2, order["TEST_REALISTIC_MAPE_%"], height=0.4, color=KAGGLE_COLOR, edgecolor="white",
        linewidth=1, label="Realistic CV inputs (skills + years)")
for yi, (a, r) in enumerate(zip(order["TEST_MAPE_%"], order["TEST_REALISTIC_MAPE_%"])):
    ax.text(a + 0.15, yi + 0.2, f"{a:.1f}%", va="center", fontsize=8)
    ax.text(r + 0.15, yi - 0.2, f"{r:.1f}%", va="center", fontsize=8)
ax.set_yticks(yy)
ax.set_yticklabels([("★ " if m == best_xgb else "") + m for m in order["model"]])
ax.set_xlabel("Average % error on the 24 Egypt test rows (MAPE) - lower is better")
ax.set_xlim(0, max(order["TEST_MAPE_%"].max(), order["TEST_REALISTIC_MAPE_%"].max()) * 1.15)
ax.grid(axis="y", visible=False)
ax.legend(loc="upper right", fontsize=9)
ax.set_title("7. Model comparison (★ = saved model, best at the top)", loc="left")
fig.tight_layout()
fig.savefig(REPORT_DIR / "07_model_comparison.png", bbox_inches="tight", facecolor="white")
plt.close(fig)

# 08: predicted vs actual on test
fig, ax = plt.subplots(figsize=(6.5, 6.2))
y_true, y_pred = test[TARGET].values, test_preds[best_xgb]
lim = [0, max(y_true.max(), y_pred.max()) * 1.08]
ax.plot(lim, lim, color=GREY, linewidth=1, linestyle="--", label="Perfect prediction")
ax.scatter(y_true, y_pred, s=60, color=EGYPT_COLOR, edgecolor="white", linewidth=1.5, zorder=3,
           label="Egypt test row")
ax.set_xlim(lim)
ax.set_ylim(lim)
fmt = matplotlib.ticker.FuncFormatter(lambda x, _p: f"{x / 1000:.0f}k")
ax.xaxis.set_major_formatter(fmt)
ax.yaxis.set_major_formatter(fmt)
ax.set_xlabel("Actual monthly salary (EGP)")
ax.set_ylabel("Predicted monthly salary (EGP)")
ax.legend(loc="upper left", fontsize=9)
ax.set_title(f"8. Predicted vs actual - {best_xgb}", loc="left", fontsize=11)
fig.tight_layout()
fig.savefig(REPORT_DIR / "08_predicted_vs_actual.png", bbox_inches="tight", facecolor="white")
plt.close(fig)

# 09: feature importance (gain), grouped back to the original columns
imp = pd.Series(final_predict.model.get_booster().get_score(importance_type="gain"))
imp = imp.reindex(FEATURE_COLUMNS).fillna(0)
grouped = imp.groupby(lambda c: c.split("=")[0]).sum()
grouped = (grouped / grouped.sum() * 100)
grouped = grouped[grouped > 0].sort_values().tail(15)  # features the model never used are dropped
fig, ax = plt.subplots(figsize=(9, 5.5))
ax.barh(grouped.index, grouped.values, color=EGYPT_COLOR, edgecolor="white", linewidth=1)
for yi, v in enumerate(grouped.values):
    ax.text(v + 0.5, yi, f"{v:.1f}%", va="center", fontsize=9)
ax.set_xlabel("Share of total importance (%)")
ax.set_xlim(0, grouped.max() * 1.15)
ax.grid(axis="y", visible=False)
ax.set_title(f"9. What the salary model relies on - {best_xgb}", loc="left", fontsize=11)
fig.tight_layout()
fig.savefig(REPORT_DIR / "09_feature_importance.png", bbox_inches="tight", facecolor="white")
plt.close(fig)

log("\n[4] Feature importance (top 10, % of total gain):")
for k, v in grouped.sort_values(ascending=False).head(10).items():
    log(f"  {k:<22} {v:5.1f}%")

log("\n[5] Test rows - actual vs predicted:")
show = test[["job_title", "experience_level", "location", TARGET]].copy()
show["predicted"] = np.round(y_pred / 500) * 500
show["error_%"] = ((show["predicted"] / show[TARGET] - 1) * 100).round(1)
log(show.to_string(index=False))

(REPORT_DIR / "model_summary.txt").write_text("\n".join(summary_lines), encoding="utf-8")
print(f"\nStep 3 Complete! Model in {MODEL_DIR}, charts + results in {REPORT_DIR}")
