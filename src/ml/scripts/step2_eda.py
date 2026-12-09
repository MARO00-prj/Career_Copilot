"""
Step 2 - Exploratory Data Analysis (EDA) for the salary dataset.

Reads the files produced by step1_prepare_data.py and saves charts + a text
summary into Data_Preprocessed/reports/.

Charts:
  01_salary_by_title_level.png   Median salary per job title & level (Egypt vs Kaggle)
  02_salary_distribution.png     How salaries are spread per level (Egypt vs Kaggle)
  03_clipped_share.png           % of Kaggle rows that hit the clipping bounds in step 1
  04_skills_heatmap.png          % of rows that have each skill, per job title
  05_context_effects.png         Effect of location / work arrangement / company size
  06_experience_vs_salary.png    Years of experience vs salary
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # save to files, no window needed
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# =========================
# 1. PATHS
# =========================
BASE_DIR = Path(__file__).resolve().parent
PROC_DIR = BASE_DIR / "data" / "processed"
REPORT_DIR = BASE_DIR / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

# =========================
# 2. STYLE (fixed colors: Egypt is always blue, Kaggle is always orange)
# =========================
EGYPT_COLOR = "#257de0"
KAGGLE_COLOR = "#f47230"
GRID_COLOR = "#e6e6e6"
TEXT_SECONDARY = "#666666"
SEQ_CMAP = matplotlib.colors.LinearSegmentedColormap.from_list(
    "blue_seq", ["#f4f8fd", "#a9cbf2", "#257de0", "#0b3b75"]
)

plt.rcParams.update({
    "figure.dpi": 110,
    "savefig.dpi": 150,
    "font.size": 10,
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#bbbbbb",
    "axes.grid": True,
    "grid.color": GRID_COLOR,
    "grid.linewidth": 0.8,
    "axes.axisbelow": True,
    "legend.frameon": False,
})

LEVELS = ["Junior", "Mid", "Senior"]
SKILL_COLS = [
    "aws", "airflow", "ci_cd", "data_visualization", "deep_learning", "django", "docker",
    "excel", "fastapi", "generative_ai", "git", "kubernetes", "llms", "linux", "mlops",
    "mlflow", "machine_learning", "mongodb", "nlp", "numpy", "pandas", "postgresql",
    "power_bi", "pytorch", "python", "rest_api", "sql", "scikit-learn", "spark",
    "statistics", "tableau", "tensorflow", "dbt",
]

summary_lines = []


def log(line=""):
    print(line)
    summary_lines.append(line)


def egp_k(x, _pos=None):
    return f"{x / 1000:.0f}k"


def save(fig, name):
    path = REPORT_DIR / name
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  -> Saved {name}")


# =========================
# 3. LOAD
# =========================
df = pd.read_csv(PROC_DIR / "salary_full_clean.csv")
egypt = df[df["source"] == "egypt_primary"].copy()
kaggle = df[df["source"] == "kaggle_scaled"].copy()
egypt_train = egypt[egypt["split"] == "train"]

# Order job titles by Egypt median salary (lowest -> highest)
TITLE_ORDER = egypt.groupby("job_title")["salary_avg"].median().sort_values().index.tolist()

log("=" * 60)
log("CAREER COPILOT - STEP 2 EDA SUMMARY")
log("=" * 60)
log(f"Total rows: {len(df)} | Egypt: {len(egypt)} | Kaggle (scaled): {len(kaggle)}")
log(f"Egypt train/test: {(egypt['split'] == 'train').sum()} / {(egypt['split'] == 'test').sum()}")
log(f"Missing values in any column: {int(df.drop(columns=['split']).isna().sum().sum())}")


# =========================
# CHART 1: Median salary by title & level (Egypt vs Kaggle)
# =========================
def chart_salary_by_title_level():
    med = df.groupby(["source", "job_title", "experience_level"])["salary_avg"].median()
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.5), sharex=True)
    y = np.arange(len(TITLE_ORDER))
    h = 0.38
    for ax, level in zip(axes, LEVELS):
        eg_vals = [med.get(("egypt_primary", t, level), np.nan) for t in TITLE_ORDER]
        kg_vals = [med.get(("kaggle_scaled", t, level), np.nan) for t in TITLE_ORDER]
        ax.barh(y + h / 2, eg_vals, height=h, color=EGYPT_COLOR, label="Egypt (real benchmark)",
                edgecolor="white", linewidth=1)
        ax.barh(y - h / 2, kg_vals, height=h, color=KAGGLE_COLOR, label="Kaggle (scaled to EGP)",
                edgecolor="white", linewidth=1)
        for yi, v in zip(y, kg_vals):
            if np.isnan(v):
                ax.text(1000, yi - h / 2, "no Kaggle data", va="center", fontsize=8, color=TEXT_SECONDARY)
        ax.set_title(level)
        ax.set_yticks(y)
        ax.set_yticklabels(TITLE_ORDER if level == "Junior" else [])
        ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(egp_k))
        ax.set_xlabel("Median monthly salary (EGP)")
        ax.grid(axis="y", visible=False)
    axes[0].legend(loc="lower right", fontsize=9)
    fig.suptitle("1. Median monthly salary by job title and level", fontsize=14, fontweight="bold", x=0.01, ha="left")
    fig.tight_layout()
    save(fig, "01_salary_by_title_level.png")

    log("\n[1] Median salary (EGP/month) - Egypt vs Kaggle scaled")
    table = med.unstack("source").round(0)
    table["kaggle_vs_egypt_%"] = ((table["kaggle_scaled"] / table["egypt_primary"] - 1) * 100).round(1)
    log(table.to_string())


# =========================
# CHART 2: Salary distribution per level
# =========================
def chart_salary_distribution():
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    for ax, level in zip(axes, LEVELS):
        k = kaggle[kaggle["experience_level"] == level]["salary_avg"]
        e = egypt[egypt["experience_level"] == level]["salary_avg"]
        bins = np.linspace(min(k.min(), e.min()), max(k.max(), e.max()), 40)
        ax.hist(k, bins=bins, color=KAGGLE_COLOR, alpha=0.85, label=f"Kaggle (n={len(k)})",
                edgecolor="white", linewidth=0.8)
        ax.plot(e, np.zeros_like(e), "|", color=EGYPT_COLOR, markersize=22, markeredgewidth=2,
                label=f"Egypt rows (n={len(e)})", clip_on=False)
        ax.set_title(level)
        ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(egp_k))
        ax.set_xlabel("Monthly salary (EGP)")
        ax.set_ylabel("Kaggle rows" if level == "Junior" else "")
        ax.legend(fontsize=8, loc="upper right")
    fig.suptitle("2. Salary distribution by level (blue ticks = each Egypt row)", fontsize=14,
                 fontweight="bold", x=0.01, ha="left")
    fig.tight_layout()
    save(fig, "02_salary_distribution.png")

    log("\n[2] Salary spread per level (EGP/month)")
    desc = df.groupby(["experience_level", "source"])["salary_avg"].describe()[["min", "25%", "50%", "75%", "max"]]
    log(desc.round(0).to_string())


# =========================
# CHART 3: Share of Kaggle rows that hit the clipping bounds from step 1
# =========================
def chart_clipped_share():
    # Rebuild the exact bounds step 1 used: [eg_min*0.70, eg_max*1.30] from Egypt TRAIN rows, rounded to 500
    stats = egypt_train.groupby(["job_title", "experience_level"])["salary_avg"].agg(["min", "max"]).reset_index()
    stats["low"] = np.round(stats["min"] * 0.70 / 500) * 500
    stats["high"] = np.round(stats["max"] * 1.30 / 500) * 500
    k = kaggle.merge(stats[["job_title", "experience_level", "low", "high"]], on=["job_title", "experience_level"])
    k["at_low"] = k["salary_avg"] <= k["low"]
    k["at_high"] = k["salary_avg"] >= k["high"]
    share = k.groupby("job_title")[["at_low", "at_high"]].mean().mul(100)
    share = share.reindex([t for t in TITLE_ORDER if t in share.index])

    fig, ax = plt.subplots(figsize=(10, 4.8))
    y = np.arange(len(share))
    ax.barh(y, share["at_low"], color="#7a9cc6", label="Pushed UP to the minimum bound",
            edgecolor="white", linewidth=1)
    ax.barh(y, share["at_high"], left=share["at_low"], color=KAGGLE_COLOR,
            label="Pushed DOWN to the maximum bound", edgecolor="white", linewidth=1)
    for yi, (lo, hi) in enumerate(zip(share["at_low"], share["at_high"])):
        ax.text(lo + hi + 0.5, yi, f"{lo + hi:.0f}%", va="center", fontsize=9)
    ax.set_yticks(y)
    ax.set_yticklabels(share.index)
    ax.set_xlabel("% of Kaggle rows for this job title")
    ax.set_xlim(0, max(60, (share.sum(axis=1).max() + 8)))
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right", fontsize=9)
    ax.set_title("3. Kaggle rows whose salary was clipped in step 1", loc="left")
    fig.tight_layout()
    save(fig, "03_clipped_share.png")

    total_low, total_high = k["at_low"].mean() * 100, k["at_high"].mean() * 100
    log("\n[3] Clipping in step 1 (Kaggle rows sitting exactly on a bound)")
    log(f"  At minimum bound: {total_low:.1f}% | At maximum bound: {total_high:.1f}% | "
        f"Total clipped: {total_low + total_high:.1f}%")
    log(share.round(1).to_string())


# =========================
# CHART 4: Skills heatmap (% of rows with each skill, per title)
# =========================
def chart_skills_heatmap():
    fig, axes = plt.subplots(2, 1, figsize=(15, 9.5), gridspec_kw={"height_ratios": [1, 1]})
    for ax, (name, data) in zip(axes, [("Egypt", egypt), ("Kaggle", kaggle)]):
        titles = [t for t in TITLE_ORDER if t in data["job_title"].unique()]
        pct = data.groupby("job_title")[SKILL_COLS].mean().reindex(titles) * 100
        im = ax.imshow(pct.values, cmap=SEQ_CMAP, vmin=0, vmax=100, aspect="auto")
        ax.set_xticks(range(len(SKILL_COLS)))
        ax.set_xticklabels(SKILL_COLS, rotation=60, ha="right", fontsize=8.5)
        ax.set_yticks(range(len(titles)))
        ax.set_yticklabels(titles, fontsize=9)
        ax.grid(False)
        ax.set_xticks(np.arange(-0.5, len(SKILL_COLS)), minor=True)
        ax.set_yticks(np.arange(-0.5, len(titles)), minor=True)
        ax.grid(which="minor", color="white", linewidth=1.5)
        ax.tick_params(which="minor", length=0)
        for i in range(pct.shape[0]):
            for j in range(pct.shape[1]):
                v = pct.values[i, j]
                if v >= 1:
                    ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=6.5,
                            color="white" if v > 55 else "#191919")
        ax.set_title(f"{name}: % of rows that require each skill", loc="left")
        cb = fig.colorbar(im, ax=ax, fraction=0.015, pad=0.01)
        cb.set_label("% of rows")
    fig.suptitle("4. Which skills appear in which job title", fontsize=14, fontweight="bold", x=0.01, ha="left")
    fig.tight_layout()
    save(fig, "04_skills_heatmap.png")

    log("\n[4] Skills")
    eg_unique = egypt.groupby("job_title")[SKILL_COLS].nunique().max(axis=1)
    log("  Egypt: number of different skill combinations per job title (1 = every row identical):")
    log("  " + ", ".join(f"{t}={n}" for t, n in eg_unique.items()))
    log(f"  Kaggle: average skills per row (out of 33): {kaggle[SKILL_COLS].sum(axis=1).mean():.2f}")
    log(f"  Kaggle: rows with ZERO of the 33 skills: {(kaggle[SKILL_COLS].sum(axis=1) == 0).mean() * 100:.1f}%")
    # Does having a skill change the (scaled) salary inside Kaggle? Compare within title+level.
    k = kaggle.copy()
    k["rel"] = k["salary_avg"] / k.groupby(["job_title", "experience_level"])["salary_avg"].transform("median")
    eff = {s: (k.loc[k[s] == 1, "rel"].mean() - k.loc[k[s] == 0, "rel"].mean()) * 100
           for s in SKILL_COLS if k[s].sum() >= 100}
    eff = pd.Series(eff).sort_values()
    log("  Kaggle: salary difference when a skill is present (same title & level), in %:")
    log("  " + ", ".join(f"{s}={v:+.1f}%" for s, v in eff.items()))


# =========================
# CHART 5: Effect of location / work arrangement / company size
# =========================
def chart_context_effects():
    # Compare each row to the median of its own (source, title, level) group -> removes title/level effect
    d = df.copy()
    d["rel"] = d["salary_avg"] / d.groupby(["source", "job_title", "experience_level"])["salary_avg"].transform("median")
    d["rel_pct"] = (d["rel"] - 1) * 100

    panels = [
        ("location", "Location", egypt, "Egypt"),
        ("work_arrangement", "Work arrangement", None, "both"),
        ("company_size", "Company size", None, "both"),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6), sharey=False)
    log("\n[5] Effect vs. the median of the same job title & level (in %)")
    for ax, (col, label, _, mode) in zip(axes, panels):
        if mode == "Egypt":
            g = d[d["source"] == "egypt_primary"].groupby(col)["rel_pct"].mean().sort_values()
            ax.barh(g.index, g.values, color=EGYPT_COLOR, edgecolor="white", linewidth=1)
            for yi, v in enumerate(g.values):
                ax.text(v + (0.4 if v >= 0 else -0.4), yi, f"{v:+.1f}%", va="center",
                        ha="left" if v >= 0 else "right", fontsize=9)
            ax.set_xlim(min(g.min(), 0) - 5, max(g.max(), 0) + 5)  # room for the value labels
            log(f"  {label} (Egypt): " + ", ".join(f"{k}={v:+.1f}%" for k, v in g.items()))
        else:
            g = d.groupby([col, "source"])["rel_pct"].mean().unstack("source")
            g = g.reindex(g["egypt_primary"].sort_values().index)
            yy = np.arange(len(g))
            ax.barh(yy + 0.2, g["egypt_primary"], height=0.4, color=EGYPT_COLOR, label="Egypt",
                    edgecolor="white", linewidth=1)
            ax.barh(yy - 0.2, g["kaggle_scaled"], height=0.4, color=KAGGLE_COLOR, label="Kaggle",
                    edgecolor="white", linewidth=1)
            ax.set_yticks(yy)
            ax.set_yticklabels(g.index)
            ax.legend(fontsize=8, loc="lower right")
            log(f"  {label} (Egypt):  " + ", ".join(f"{k}={v:+.1f}%" for k, v in g["egypt_primary"].items()))
            log(f"  {label} (Kaggle): " + ", ".join(f"{k}={v:+.1f}%" for k, v in g["kaggle_scaled"].items()))
        ax.axvline(0, color="#999999", linewidth=1)
        ax.set_title(label)
        ax.set_xlabel("% above / below the typical salary")
        ax.grid(axis="y", visible=False)
    fig.suptitle("5. Does location, work arrangement or company size change the salary?", fontsize=14,
                 fontweight="bold", x=0.01, ha="left")
    fig.tight_layout()
    save(fig, "05_context_effects.png")

    combo = egypt.groupby(["location", "work_arrangement", "company_size"]).size()
    log("  Egypt combinations of location / arrangement / size (each always appears together):")
    for idx, n in combo.items():
        log(f"    {' / '.join(idx)}: {n} rows")


# =========================
# CHART 6: Years of experience vs salary
# =========================
def chart_experience():
    fig, ax = plt.subplots(figsize=(10, 5))
    k = kaggle.groupby("years_of_experience")["salary_avg"].agg(["median", "count"])
    k = k[k["count"] >= 30]
    q = kaggle.groupby("years_of_experience")["salary_avg"].quantile([0.25, 0.75]).unstack().loc[k.index]
    ax.fill_between(k.index, q[0.25], q[0.75], color=KAGGLE_COLOR, alpha=0.18, linewidth=0,
                    label="Kaggle middle 50%")
    ax.plot(k.index, k["median"], color=KAGGLE_COLOR, linewidth=2, marker="o", markersize=5,
            label="Kaggle median")
    e = egypt.groupby("years_of_experience")["salary_avg"]
    ax.scatter(egypt["years_of_experience"], egypt["salary_avg"], color=EGYPT_COLOR, s=28, alpha=0.6,
               edgecolor="white", linewidth=1, zorder=3, label="Egypt rows")
    ax.plot(e.median().index, e.median().values, color=EGYPT_COLOR, linewidth=2, zorder=3, label="Egypt median")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(egp_k))
    ax.set_xlabel("Years of experience")
    ax.set_ylabel("Monthly salary (EGP)")
    ax.legend(fontsize=9, loc="upper left")
    ax.set_title("6. Years of experience vs salary", loc="left")
    fig.tight_layout()
    save(fig, "06_experience_vs_salary.png")

    log("\n[6] Years of experience")
    log(f"  Egypt has only these values: {sorted(float(v) for v in egypt['years_of_experience'].unique())}")
    log(f"  Kaggle range: {kaggle['years_of_experience'].min():.0f}-{kaggle['years_of_experience'].max():.0f} years")
    corr_k = kaggle[["years_of_experience", "salary_avg"]].corr().iloc[0, 1]
    corr_e = egypt[["years_of_experience", "salary_avg"]].corr().iloc[0, 1]
    log(f"  Correlation years vs salary: Egypt={corr_e:.2f} | Kaggle={corr_k:.2f}")
    ylev = kaggle.groupby("experience_level")["years_of_experience"].agg(["min", "median", "max"])
    log("  Kaggle years per level:\n" + ylev.to_string())


if __name__ == "__main__":
    print("\nBuilding charts...")
    chart_salary_by_title_level()
    chart_salary_distribution()
    chart_clipped_share()
    chart_skills_heatmap()
    chart_context_effects()
    chart_experience()

    (REPORT_DIR / "eda_summary.txt").write_text("\n".join(summary_lines), encoding="utf-8")
    print(f"\nStep 2 Complete! Charts + eda_summary.txt saved in: {REPORT_DIR}")
