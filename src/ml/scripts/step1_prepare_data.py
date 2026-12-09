import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

# =========================
# 1. PATHS CONFIGURATION
# =========================
# Paths are relative to THIS script's folder, so it works no matter which
# folder the terminal is in when you run it.
#   Copilot_Career_Project/
#   ├── dataset/                 <- raw CSVs live here (RAW_DIR)
#   └── Data_Preprocessed/
#       ├── step1_prepare_data.py
#       └── data/processed/      <- outputs go here (OUT_DIR)
BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR.parent / "dataset"
OUT_DIR = BASE_DIR / "data" / "processed"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def find_file(filename: str) -> Path:
    matches = list(RAW_DIR.rglob(filename))
    if not matches:
        raise FileNotFoundError(f"Could not find {filename} inside {RAW_DIR.resolve()}")
    return matches[0]


# =========================
# 2. CANONICAL SKILLS TAXONOMY (33 Core + Extra Tech Skills)
# =========================
CORE_SKILL_ALIASES = {
    "aws": ["aws", "amazon web services", "s3", "ec2", "sagemaker", "lambda", "bedrock"],
    "airflow": ["airflow", "apache airflow"],
    "ci_cd": ["ci/cd", "ci_cd", "cicd", "github actions", "jenkins", "gitlab ci"],
    "data_visualization": ["data visualization", "data viz", "matplotlib", "seaborn", "plotly"],
    "deep_learning": ["deep learning", "neural networks", "cnn", "rnn", "transformers"],
    "django": ["django", "django rest framework", "drf"],
    "docker": ["docker", "containers", "containerization", "dockerfile"],
    "excel": ["excel", "ms excel", "microsoft excel", "spreadsheets"],
    "fastapi": ["fastapi", "fast api"],
    "generative_ai": ["generative ai", "genai", "gen ai", "rag", "langchain", "diffusion"],
    "git": ["git", "github", "gitlab", "version control"],
    "kubernetes": ["kubernetes", "k8s"],
    "llms": ["llm", "llms", "large language models", "large language model", "openai", "gpt", "claude"],
    "linux": ["linux", "ubuntu", "bash", "shell scripting", "unix"],
    "mlops": ["mlops", "ml ops", "model deployment", "model monitoring"],
    "mlflow": ["mlflow", "ml flow"],
    "machine_learning": ["machine learning", "ml", "supervised learning", "xgboost", "lightgbm"],
    "mongodb": ["mongodb", "mongo", "nosql"],
    "nlp": ["nlp", "natural language processing", "spacy", "nltk", "hugging face", "huggingface"],
    "numpy": ["numpy"],
    "pandas": ["pandas"],
    "postgresql": ["postgresql", "postgres", "psql"],
    "power_bi": ["power bi", "powerbi", "microsoft power bi", "dax"],
    "pytorch": ["pytorch", "torch"],
    "python": ["python", "python3"],
    "rest_api": ["rest api", "restful", "rest apis", "api development", "apis"],
    "sql": ["sql", "mysql", "sqlite", "sql server", "t-sql", "pl/sql"],
    "scikit-learn": ["scikit-learn", "scikit learn", "sklearn"],
    "spark": ["spark", "pyspark", "apache spark"],
    "statistics": ["statistics", "statistical analysis", "probability", "hypothesis testing", "a/b testing"],
    "tableau": ["tableau"],
    "tensorflow": ["tensorflow", "tf", "keras"],
    "dbt": ["dbt", "data build tool"],
}

EXTRA_TAXONOMY_SKILLS = {
    "react": ["react", "reactjs", "react.js"],
    "javascript": ["javascript", "js", "ecmascript"],
    "typescript": ["typescript", "ts"],
    "node_js": ["node.js", "nodejs", "express.js"],
    "html_css": ["html", "html5", "css", "css3", "tailwind", "tailwind css"],
    "java": ["java", "spring boot", "spring"],
    "csharp_dotnet": ["c#", ".net", "asp.net", "dotnet", "entity framework"],
    "cpp": ["c++", "cpp"],
    "r": ["r programming", "rstudio"],
    "gcp": ["gcp", "google cloud", "google cloud platform", "bigquery"],
    "azure": ["azure", "microsoft azure", "azure ml"],
    "terraform": ["terraform", "infrastructure as code", "iac"],
    "computer_vision": ["computer vision", "opencv", "yolo", "image processing"],
    "redis": ["redis"],
    "kafka": ["kafka", "apache kafka"],
    "snowflake": ["snowflake"],
    "hadoop": ["hadoop", "hive"],
    "scala": ["scala"],
    "go": ["golang"],
    "flask": ["flask"],
    "graphql": ["graphql"],
    "dynamodb": ["dynamodb", "amazon dynamodb"],
}

CORE_SKILLS = list(CORE_SKILL_ALIASES.keys())


def build_regex_map(alias_dict: dict) -> dict:
    compiled = {}
    for canonical, aliases in alias_dict.items():
        patterns = [r"(?<!\w)" + re.escape(a.lower()) + r"(?!\w)" for a in aliases]
        compiled[canonical] = re.compile("|".join(patterns), flags=re.IGNORECASE)
    return compiled


CORE_SKILL_REGEX = build_regex_map(CORE_SKILL_ALIASES)


def extract_core_skill_flags(text: str) -> dict:
    text = str(text or "")
    return {skill: int(bool(pattern.search(text))) for skill, pattern in CORE_SKILL_REGEX.items()}


# =========================
# 3. JOB TITLE & CATEGORY MAPPERS
# =========================
def map_job_title(title: str):
    t = str(title).lower().strip()
    if any(k in t for k in ["mlops", "ml ops", "machine learning operations"]):
        return "MLOps Engineer"
    if any(k in t for k in ["ai engineer", "ai software", "ai developer", "nlp", "generative ai", "llm", "ai research", "ai specialist", "computer vision", "autonomous"]):
        return "AI Engineer"
    if any(k in t for k in ["machine learning", "ml engineer", "deep learning", "research engineer", "robotics"]):
        return "Machine Learning Engineer"
    if any(k in t for k in ["data engineer", "data architect", "etl", "analytics engineer", "big data"]):
        return "Data Engineer"
    if any(k in t for k in ["data scientist", "research scientist", "applied scientist", "quantitative"]):
        return "Data Scientist"
    if any(k in t for k in ["business intelligence", "bi ", "bi analyst", "power bi", "tableau"]):
        return "Business Intelligence Analyst"
    if any(k in t for k in ["data analyst", "data analist", "analytics"]):
        return "Data Analyst"
    if any(k in t for k in ["python", "backend", "back-end", "software engineer", "software developer"]):
        return "Python Backend Developer"
    return None


EXP_MAP = {"EN": "Junior", "Entry": "Junior", "Junior": "Junior",
           "MI": "Mid", "Mid": "Mid",
           "SE": "Senior", "EX": "Senior", "Senior": "Senior"}

SIZE_MAP = {"S": "Startup", "Startup": "Startup", "Small": "Startup",
            "M": "Medium", "Medium": "Medium",
            "L": "Large", "Large": "Large"}


def map_work_arrangement(remote_ratio) -> str:
    try:
        r = int(float(remote_ratio))
    except Exception:
        return "Hybrid"
    if r >= 80:
        return "Remote"
    if r >= 25:
        return "Hybrid"
    return "On-site"


# =========================
# 4. PREPARE SALARY DATASET
# =========================
def prepare_salary_data():
    print("\n[1/3] Preparing Salary Predictor Dataset...")
    egypt_df = pd.read_csv(find_file("egypt_tech_salary_skills_dataset.csv"))

    # Standardize primary Egypt dataset
    egypt_clean = pd.DataFrame()
    egypt_clean["job_title"] = egypt_df["job_title"]
    egypt_clean["experience_level"] = egypt_df["experience_level"]
    egypt_clean["years_of_experience"] = egypt_df["years_of_experience"].astype(float)
    egypt_clean["company_size"] = egypt_df["company_size"]
    egypt_clean["location"] = egypt_df["company_location"]
    egypt_clean["work_arrangement"] = egypt_df["work_arrangement"]
    egypt_clean["salary_min"] = egypt_df["salary_min_egp_monthly"].astype(float)
    egypt_clean["salary_max"] = egypt_df["salary_max_egp_monthly"].astype(float)
    egypt_clean["salary_avg"] = egypt_df["salary_avg_egp_monthly"].astype(float)
    for s in CORE_SKILLS:
        egypt_clean[s] = egypt_df[s].astype(int)
    egypt_clean["source"] = "egypt_primary"
    egypt_clean["sample_weight"] = 15.0

    # FIX (data leakage): split the Egypt rows into train/test FIRST.
    # Every (job_title, experience_level) group has 5 rows, so stratifying on it
    # puts exactly 1 row of each group in the test set (24 test rows).
    eg_strat = egypt_clean["job_title"] + "_" + egypt_clean["experience_level"]
    egypt_train, egypt_test = train_test_split(
        egypt_clean, test_size=0.20, random_state=42, stratify=eg_strat
    )

    # Compute Egyptian benchmark medians & bounds per (job_title, experience_level)
    # from the TRAIN rows only, so the test rows never influence the Kaggle scaling.
    eg_stats = (
        egypt_train.groupby(["job_title", "experience_level"])["salary_avg"]
        .agg(["median", "min", "max"])
        .reset_index()
        .rename(columns={"median": "eg_median", "min": "eg_min", "max": "eg_max"})
    )

    # Load Kaggle AI Job datasets (with skills + years_experience)
    kaggle_dfs = []
    for fname in ["ai_job_dataset.csv", "ai_job_dataset1.csv"]:
        p = find_file(fname)
        kdf = pd.read_csv(p)
        kaggle_dfs.append(kdf)

    kaggle_raw = pd.concat(kaggle_dfs, ignore_index=True)
    kaggle_raw = kaggle_raw.drop_duplicates(
        subset=["job_title", "salary_usd", "experience_level", "years_experience", "required_skills", "company_size"]
    )

    # Map schema
    kaggle_raw["mapped_title"] = kaggle_raw["job_title"].apply(map_job_title)
    kaggle_raw = kaggle_raw.dropna(subset=["mapped_title"]).copy()
    kaggle_raw["mapped_exp"] = kaggle_raw["experience_level"].map(EXP_MAP)
    kaggle_raw = kaggle_raw.dropna(subset=["mapped_exp"]).copy()

    # Market scaling factor per (job_title, experience_level)
    k_medians = (
        kaggle_raw.groupby(["mapped_title", "mapped_exp"])["salary_usd"]
        .median()
        .reset_index()
        .rename(columns={"mapped_title": "job_title", "mapped_exp": "experience_level", "salary_usd": "usd_median"})
    )
    scale_table = eg_stats.merge(k_medians, on=["job_title", "experience_level"], how="inner")
    scale_table["egp_per_usd_factor"] = scale_table["eg_median"] / scale_table["usd_median"]

    kaggle_merged = kaggle_raw.merge(
        scale_table,
        left_on=["mapped_title", "mapped_exp"],
        right_on=["job_title", "experience_level"],
        how="inner",
    )

    # Compute scaled EGP monthly salaries & clip extreme global outliers
    scaled_avg = kaggle_merged["salary_usd"] * kaggle_merged["egp_per_usd_factor"]
    scaled_avg = np.clip(
        scaled_avg,
        kaggle_merged["eg_min"] * 0.70,
        kaggle_merged["eg_max"] * 1.30,
    )
    scaled_avg = np.round(scaled_avg / 500) * 500

    # Build clean Kaggle DataFrame matching exact architecture schema
    kaggle_clean = pd.DataFrame()
    kaggle_clean["job_title"] = kaggle_merged["job_title_y"]
    kaggle_clean["experience_level"] = kaggle_merged["experience_level_y"]
    kaggle_clean["years_of_experience"] = kaggle_merged["years_experience"].astype(float).clip(0, 15)
    kaggle_clean["company_size"] = kaggle_merged["company_size"].map(SIZE_MAP).fillna("Medium")
    kaggle_clean["work_arrangement"] = kaggle_merged["remote_ratio"].apply(map_work_arrangement)
    kaggle_clean["location"] = np.where(kaggle_clean["work_arrangement"] == "Remote", "Remote", "Other_Egypt_Scaled")
    kaggle_clean["salary_avg"] = scaled_avg
    kaggle_clean["salary_min"] = np.round((scaled_avg * 0.75) / 500) * 500
    kaggle_clean["salary_max"] = np.round((scaled_avg * 1.25) / 500) * 500

    # Extract 33 binary skill flags from required_skills
    skill_flags_df = pd.DataFrame(
        [extract_core_skill_flags(txt) for txt in kaggle_merged["required_skills"]]
    )
    kaggle_clean = pd.concat([kaggle_clean.reset_index(drop=True), skill_flags_df.reset_index(drop=True)], axis=1)
    kaggle_clean["source"] = "kaggle_scaled"
    kaggle_clean["sample_weight"] = 1.0

    # Train = Egypt train rows + all scaled Kaggle rows.
    # Test  = Egypt test rows only: Kaggle salaries are converted estimates, so
    # only real Egyptian rows can tell us how good the model is for Egypt.
    train_df = pd.concat([egypt_train, kaggle_clean], ignore_index=True)
    test_df = egypt_test.reset_index(drop=True)
    train_df["split"] = "train"
    test_df["split"] = "test"
    full_df = pd.concat([train_df, test_df], ignore_index=True)

    full_df.to_csv(OUT_DIR / "salary_full_clean.csv", index=False)
    train_df.to_csv(OUT_DIR / "salary_train.csv", index=False)
    test_df.to_csv(OUT_DIR / "salary_test.csv", index=False)

    print(f"  -> Egypt Primary rows: {len(egypt_clean)} (train {len(egypt_train)} / test {len(egypt_test)})")
    print(f"  -> Kaggle Scaled rows: {len(kaggle_clean)} (all in train)")
    print("  -> Kaggle rows per job title:")
    for title, n in kaggle_clean["job_title"].value_counts().items():
        print(f"       {title:<32} {n}")
    print(f"  -> Train shape: {train_df.shape} | Test shape: {test_df.shape}")
    print("  -> Saved: salary_full_clean.csv, salary_train.csv, salary_test.csv")


# =========================
# 5. BUILD UNIFIED SKILLS TAXONOMY JSON
# =========================
def build_skills_taxonomy():
    print("\n[2/3] Building Unified Skills Taxonomy...")
    taxonomy = {
        "core_salary_skills": CORE_SKILL_ALIASES,
        "extended_tech_skills": EXTRA_TAXONOMY_SKILLS,
        "all_skills": {**CORE_SKILL_ALIASES, **EXTRA_TAXONOMY_SKILLS},
        "canonical_job_titles": [
            "Data Analyst",
            "Business Intelligence Analyst",
            "Data Scientist",
            "Machine Learning Engineer",
            "AI Engineer",
            "Data Engineer",
            "Python Backend Developer",
            "MLOps Engineer",
        ],
    }

    with open(OUT_DIR / "skills_taxonomy.json", "w", encoding="utf-8") as f:
        json.dump(taxonomy, f, indent=2, ensure_ascii=False)

    print(f"  -> Core skills (for XGBoost): {len(CORE_SKILL_ALIASES)}")
    print(f"  -> Total taxonomy skills (for CV Parser & Match Engine): {len(taxonomy['all_skills'])}")
    print("  -> Saved: skills_taxonomy.json")


# =========================
# 6. PREPARE NLP / CV PARSER & MATCH ENGINE DATASETS
# =========================
def prepare_nlp_data():
    print("\n[3/3] Preparing NLP (CV Parser & Match Score) Datasets...")

    # A. Clean Job Descriptions dataset
    jd_df = pd.read_csv(find_file("job_dataset.csv"))
    jd_df = jd_df.dropna(subset=["Title", "Skills"]).copy()
    jd_df["full_jd_text"] = (
        "Job Title: " + jd_df["Title"].astype(str)
        + "\nExperience Level: " + jd_df["ExperienceLevel"].astype(str)
        + " (" + jd_df["YearsOfExperience"].astype(str) + " years)"
        + "\nRequired Skills: " + jd_df["Skills"].astype(str)
        + "\nResponsibilities: " + jd_df["Responsibilities"].fillna("").astype(str)
    )
    jd_df.to_csv(OUT_DIR / "jds_clean.csv", index=False)
    print(f"  -> Clean JDs saved: {len(jd_df)} rows (jds_clean.csv)")

    # B. Structured Validation Resumes (ground truth for CV Parser evaluation)
    res1200 = pd.read_csv(find_file("resume_dataset_1200.csv"))
    res1200["Current_Job_Title"] = res1200["Current_Job_Title"].fillna("Entry Level Candidate")
    res1200.to_csv(OUT_DIR / "resumes_validation.csv", index=False)
    print(f"  -> Structured Validation Resumes saved: {len(res1200)} rows (resumes_validation.csv)")

    # C. Tech-focused Raw Resumes from Resume.csv (optional: skip if not downloaded yet)
    try:
        resume_path = find_file("Resume.csv")
    except FileNotFoundError:
        print(f"  -> WARNING: Resume.csv not found in {RAW_DIR}, skipping resumes_raw_tech.csv")
        return
    res_raw = pd.read_csv(resume_path)
    tech_categories = ["INFORMATION-TECHNOLOGY", "ENGINEERING", "DIGITAL-MEDIA", "CONSULTANT", "BUSINESS-DEVELOPMENT"]
    res_tech = res_raw[res_raw["Category"].str.upper().isin(tech_categories)][["ID", "Category", "Resume_str"]].copy()
    res_tech["Resume_str"] = res_tech["Resume_str"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    res_tech.to_csv(OUT_DIR / "resumes_raw_tech.csv", index=False)
    print(f"  -> Tech Raw Resumes saved: {len(res_tech)} rows (resumes_raw_tech.csv)")


if __name__ == "__main__":
    prepare_salary_data()
    build_skills_taxonomy()
    prepare_nlp_data()
    print("\nStep 1 Complete! All processed files are in:", OUT_DIR.resolve())