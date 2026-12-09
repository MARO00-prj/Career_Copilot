"""
Step 5 - Build & evaluate the Match Score Engine (Cosine Similarity + Skill Gaps).

Reads  : data/processed/skills_taxonomy.json
         data/processed/jds_clean.csv           (1,067 clean Job Descriptions)
         data/processed/resumes_validation.csv  (1,200 labelled CVs)
Saves  : models/match_engine.py                 (clean Lambda-ready module)
         reports/12_match_engine_evaluation.png
         reports/match_engine_summary.txt
"""
import json
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# =========================
# 1. PATHS & SETTINGS
# =========================
BASE_DIR = Path(__file__).resolve().parent
PROC_DIR = BASE_DIR / "data" / "processed"
REPORT_DIR = BASE_DIR / "reports"
MODEL_DIR = BASE_DIR / "models"
REPORT_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR.mkdir(parents=True, exist_ok=True)

EGYPT_COLOR, KAGGLE_COLOR = "#257de0", "#f47230"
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
# 2. LOAD TAXONOMY & COMPILE SKILL EXTRACTOR
# =========================
with open(PROC_DIR / "skills_taxonomy.json", "r", encoding="utf-8") as f:
    TAXONOMY = json.load(f)

ALL_SKILLS = TAXONOMY["all_skills"]
SKILL_NAMES = sorted(ALL_SKILLS.keys())
SKILL_INDEX = {s: i for i, s in enumerate(SKILL_NAMES)}

SKILL_REGEX = {
    canon: re.compile(
        "|".join(r"(?<!\w)" + re.escape(a.lower()) + r"(?!\w)" for a in aliases),
        flags=re.IGNORECASE,
    )
    for canon, aliases in ALL_SKILLS.items()
}


def extract_skills_from_text(text: str) -> list:
    """Extract canonical taxonomy skills from any raw Job Description or CV text."""
    text = str(text or "")
    return sorted(skill for skill, pat in SKILL_REGEX.items() if pat.search(text))


def skills_to_vector(skills: list) -> np.ndarray:
    """Convert a list of canonical skill names into a 55-dim binary vector."""
    vec = np.zeros(len(SKILL_NAMES), dtype=float)
    for s in skills:
        idx = SKILL_INDEX.get(s)
        if idx is not None:
            vec[idx] = 1.0
    return vec


def compute_match_score(cv_skills: list, jd_text_or_skills) -> dict:
    """
    Compute Cosine Similarity Match Score (0-100%) and Skill Gaps between CV and JD.
    `jd_text_or_skills` can be either raw JD text (str) or a pre-extracted list of skills.
    """
    if isinstance(jd_text_or_skills, str):
        jd_skills = extract_skills_from_text(jd_text_or_skills)
    else:
        jd_skills = sorted({s for s in jd_text_or_skills if s in SKILL_INDEX})

    cv_set = {s for s in cv_skills if s in SKILL_INDEX}
    jd_set = set(jd_skills)

    matched = sorted(cv_set & jd_set)
    missing = sorted(jd_set - cv_set)
    extra = sorted(cv_set - jd_set)

    v_cv = skills_to_vector(list(cv_set))
    v_jd = skills_to_vector(list(jd_set))
    denom = float(np.linalg.norm(v_cv) * np.linalg.norm(v_jd))
    cosine_sim = float(np.dot(v_cv, v_jd) / denom) if denom > 0 else 0.0

    jd_coverage = (len(matched) / len(jd_set)) if jd_set else 0.0

    return {
        "match_score": round(cosine_sim * 100.0, 1),
        "cosine_similarity": round(cosine_sim, 4),
        "jd_coverage_pct": round(jd_coverage * 100.0, 1),
        "matched_skills": matched,
        "skill_gaps": missing,
        "extra_skills": extra,
        "jd_extracted_skills": sorted(jd_set),
    }


# =========================
# 3. EXPORT STANDALONE LAMBDA-READY MODULE (models/match_engine.py)
# =========================
LAMBDA_MODULE_CODE = '''"""Lambda-ready Match Score Engine (Cosine Similarity + Skill Gaps)."""
import json
import re
from pathlib import Path
import numpy as np


class MatchScoreEngine:
    def __init__(self, taxonomy_path: str | Path):
        with open(taxonomy_path, "r", encoding="utf-8") as f:
            taxonomy = json.load(f)
        all_skills = taxonomy["all_skills"]
        self.skill_names = sorted(all_skills.keys())
        self.skill_index = {s: i for i, s in enumerate(self.skill_names)}
        self.skill_regex = {
            canon: re.compile(
                "|".join(r"(?<!\\w)" + re.escape(a.lower()) + r"(?!\\w)" for a in aliases),
                flags=re.IGNORECASE,
            )
            for canon, aliases in all_skills.items()
        }

    def extract_skills(self, text: str) -> list[str]:
        text = str(text or "")
        return sorted(s for s, pat in self.skill_regex.items() if pat.search(text))

    def _vectorize(self, skills: set[str]) -> np.ndarray:
        vec = np.zeros(len(self.skill_names), dtype=float)
        for s in skills:
            idx = self.skill_index.get(s)
            if idx is not None:
                vec[idx] = 1.0
        return vec

    def score(self, cv_skills: list[str], jd_text_or_skills: str | list[str]) -> dict:
        if isinstance(jd_text_or_skills, str):
            jd_set = set(self.extract_skills(jd_text_or_skills))
        else:
            jd_set = {s for s in jd_text_or_skills if s in self.skill_index}

        cv_set = {s for s in cv_skills if s in self.skill_index}
        matched = sorted(cv_set & jd_set)
        missing = sorted(jd_set - cv_set)
        extra = sorted(cv_set - jd_set)

        v_cv = self._vectorize(cv_set)
        v_jd = self._vectorize(jd_set)
        denom = float(np.linalg.norm(v_cv) * np.linalg.norm(v_jd))
        cosine_sim = float(np.dot(v_cv, v_jd) / denom) if denom > 0 else 0.0
        coverage = (len(matched) / len(jd_set)) if jd_set else 0.0

        return {
            "match_score": round(cosine_sim * 100.0, 1),
            "cosine_similarity": round(cosine_sim, 4),
            "jd_coverage_pct": round(coverage * 100.0, 1),
            "matched_skills": matched,
            "skill_gaps": missing,
            "extra_skills": extra,
        }
'''

# =========================
# 4. RUN EVALUATION & SANITY CHECKS
# =========================
if __name__ == "__main__":
    log("=" * 70)
    log("CAREER COPILOT - STEP 5 MATCH SCORE ENGINE (COSINE SIMILARITY)")
    log("=" * 70)

    jds_df = pd.read_csv(PROC_DIR / "jds_clean.csv")
    val_df = pd.read_csv(PROC_DIR / "resumes_validation.csv")

    jds_df["extracted_skills"] = jds_df["full_jd_text"].apply(extract_skills_from_text)
    jds_with_skills = jds_df[jds_df["extracted_skills"].map(len) >= 2].reset_index(drop=True)

    log(f"\n[1] Job Descriptions Dataset:")
    log(f"  Total JDs: {len(jds_df)} | JDs with >=2 taxonomy skills: {len(jds_with_skills)}")
    log(f"  Avg taxonomy skills per JD: {jds_with_skills['extracted_skills'].map(len).mean():.2f}")

    # Test 3 distinct candidate profiles against all JDs to verify ranking behavior
    profiles = {
        "AI / LLM Engineer": [
            "python", "pytorch", "nlp", "llms", "generative_ai", "fastapi", "docker", "aws", "sql", "git", "linux"
        ],
        "Data Analyst": [
            "python", "sql", "excel", "power_bi", "tableau", "pandas", "data_visualization", "statistics"
        ],
        "Full-Stack Web Dev": [
            "react", "javascript", "typescript", "node_js", "html_css", "postgresql", "mongodb", "git", "rest_api"
        ],
    }

    log("\n[2] Sanity Check — Top 3 Matching JDs per Candidate Profile:")
    profile_top_scores = {}
    for prof_name, prof_skills in profiles.items():
        ranked = []
        for _, jrow in jds_with_skills.iterrows():
            res = compute_match_score(prof_skills, jrow["extracted_skills"])
            ranked.append((jrow["Title"], jrow["ExperienceLevel"], res))
        ranked.sort(key=lambda x: x[2]["match_score"], reverse=True)
        profile_top_scores[prof_name] = [r[2]["match_score"] for r in ranked]

        log(f"\n  Profile: {prof_name}")
        for title, lvl, r in ranked[:3]:
            log(f"    -> {title} ({lvl}): Match={r['match_score']}% | Coverage={r['jd_coverage_pct']}% | "
                f"Matched={r['matched_skills']} | Gaps={r['skill_gaps']}")

    # Evaluate random vs same-role CV-to-JD score separation on validation CVs
    rng = np.random.default_rng(42)
    sample_cvs = val_df[val_df["Skills"].apply(lambda s: len(extract_skills_from_text(s)) >= 3)].head(200)
    best_scores, random_scores = [], []
    gap_counter = {}

    for _, crow in sample_cvs.iterrows():
        c_skills = extract_skills_from_text(crow["Skills"])
        rand_jd = jds_with_skills.iloc[int(rng.integers(0, len(jds_with_skills)))]
        random_scores.append(compute_match_score(c_skills, rand_jd["extracted_skills"])["match_score"])

        # Find best matching JD among a 50-JD sample
        sub_jds = jds_with_skills.sample(50, random_state=42)
        scored = [compute_match_score(c_skills, js) for js in sub_jds["extracted_skills"]]
        best = max(scored, key=lambda x: x["match_score"])
        best_scores.append(best["match_score"])
        for g in best["skill_gaps"]:
            gap_counter[g] = gap_counter.get(g, 0) + 1

    log("\n[3] Validation Score Separation (200 Tech CVs):")
    log(f"  Mean Match Score vs Random JD      : {np.mean(random_scores):.1f}%")
    log(f"  Mean Match Score vs Best-Fit JD    : {np.mean(best_scores):.1f}%")

    # Save standalone Lambda module
    (MODEL_DIR / "match_engine.py").write_text(LAMBDA_MODULE_CODE, encoding="utf-8")
    log(f"\n[4] Saved Lambda-ready module: {MODEL_DIR / 'match_engine.py'}")

    # Chart 12: Match Score distribution & Top Skill Gaps
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    bins = np.linspace(0, 100, 21)
    axes[0].hist(random_scores, bins=bins, color=KAGGLE_COLOR, alpha=0.8, edgecolor="white", label="Random JD pair")
    axes[0].hist(best_scores, bins=bins, color=EGYPT_COLOR, alpha=0.85, edgecolor="white", label="Best-fit JD")
    axes[0].set_xlabel("Match Score (%)")
    axes[0].set_ylabel("Number of CVs")
    axes[0].legend(fontsize=9, loc="upper right")
    axes[0].set_title("Match score: random vs best-fit JD (n=200)", loc="left")

    top_gaps = pd.Series(gap_counter).sort_values().tail(12)
    axes[1].barh(top_gaps.index, top_gaps.values, color=EGYPT_COLOR, edgecolor="white", linewidth=1)
    for yi, v in enumerate(top_gaps.values):
        axes[1].text(v + 0.5, yi, str(int(v)), va="center", fontsize=9)
    axes[1].set_xlabel("Frequency in skill gaps")
    axes[1].set_xlim(0, top_gaps.max() * 1.15)
    axes[1].grid(axis="y", visible=False)
    axes[1].set_title("Most common missing skills (skill gaps)", loc="left")

    fig.suptitle("12. Match Score Engine evaluation (Cosine Similarity on 55-skill vectors)",
                 fontsize=13, fontweight="bold", x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(REPORT_DIR / "12_match_engine_evaluation.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)

    (REPORT_DIR / "match_engine_summary.txt").write_text("\n".join(summary_lines), encoding="utf-8")
    print(f"\nStep 5 Complete! Module saved in {MODEL_DIR / 'match_engine.py'}, chart in {REPORT_DIR}")