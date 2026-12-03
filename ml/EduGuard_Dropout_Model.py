# %% [markdown]
# # EduGuard – Student Dropout Early-Warning Model
# **Business question:** *At the end of a student's first semester, can we predict who will drop out, so that advisors can step in before it happens?*
#
# * **Task:** binary classification. Target = `Dropout` (1) vs `Graduate` (0).
# * **Training data:** students whose outcome is known (Dropout or Graduate).
# * **Live scoring:** students who are still **Enrolled**. Their outcome is unknown, and they are the ones the institution can still help.
# * **Early-warning design:** we only use information available **at the end of semester 1**: admission data, demographics, finance, and semester-1 results. Semester-2 data is deliberately excluded.
# * **Models:** Logistic Regression and a Decision Tree, as required by the brief.
#
# Data source: SQL Server view `dw.vw_ML_Dataset`, which the SSIS ETL builds.

# %%
# pip install pandas scikit-learn matplotlib pyodbc
import warnings, os
warnings.filterwarnings("ignore")
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.model_selection import train_test_split
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier, plot_tree
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score,
                             roc_auc_score, confusion_matrix, ConfusionMatrixDisplay,
                             classification_report, RocCurveDisplay)

RANDOM_STATE = 42
SQL_SERVER   = r"localhost"        # <-- change to your instance, e.g. r".\SQLEXPRESS"
DATABASE     = "EduGuardDW"
PROJECT_DIR  = os.path.abspath(os.path.join(os.getcwd(), ".."))   # notebook lives in project/ml
OUTPUT_DIR   = os.path.join(PROJECT_DIR, "data", "ml_output")
os.makedirs(OUTPUT_DIR, exist_ok=True)
FIG_DIR      = os.path.join(PROJECT_DIR, "docs", "img")     # charts are also saved for the report
os.makedirs(FIG_DIR, exist_ok=True)

def save_fig(name):
    plt.savefig(os.path.join(FIG_DIR, name), dpi=150, bbox_inches="tight")

# %% [markdown]
# ## 1. Load the data from the data warehouse
# The primary source is the SQL Server view built by the ETL. If SQL Server can't be reached (for example, when a team member is working without the database), the notebook falls back to the original UCI file and maps it to **the same columns**. The output says which source was used.

# %%
def load_from_sql():
    import pyodbc
    drivers = [d for d in pyodbc.drivers() if "SQL Server" in d]
    conn = pyodbc.connect(f"DRIVER={{{drivers[-1]}}};SERVER={SQL_SERVER};DATABASE={DATABASE};"
                          "Trusted_Connection=yes;TrustServerCertificate=yes;", timeout=5)
    return pd.read_sql("SELECT * FROM dw.vw_ML_Dataset", conn)

def load_from_uci_fallback():
    raw = pd.read_csv(os.path.join(PROJECT_DIR, "data", "source_uci", "data.csv"), sep=";")
    raw.columns = [c.strip() for c in raw.columns]
    ref = lambda f: pd.read_csv(os.path.join(PROJECT_DIR, "data", "raw", f))
    courses, modes = ref("ref_courses.csv"), ref("ref_application_modes.csv")
    prevq, parq   = ref("ref_previous_qualifications.csv"), ref("ref_parent_qualifications.csv")
    rank = {"Unknown": 0, "Primary or less": 1, "Basic": 2, "Secondary": 3, "Higher": 4}
    plevel = parq.set_index("qualification_code")["education_level"]
    m_lvl = raw["Mother's qualification"].map(plevel).fillna("Unknown")
    f_lvl = raw["Father's qualification"].map(plevel).fillna("Unknown")
    marital = {1: "Single", 2: "Married", 3: "Widower", 4: "Divorced", 5: "De facto union", 6: "Legally separated"}
    s1 = "Curricular units 1st sem "
    df = pd.DataFrame({
        "StudentID": [f"STU{i:05d}" for i in range(1, len(raw) + 1)],
        "Gender": raw["Gender"].map({1: "Male", 0: "Female"}),
        "AgeAtEnrollment": raw["Age at enrollment"],
        "MaritalStatus": raw["Marital status"].map(marital),
        "IsDisplaced": raw["Displaced"], "HasSpecialNeeds": raw["Educational special needs"],
        "IsInternational": raw["International"],
        "IsFirstGeneration": ((m_lvl != "Higher") & (f_lvl != "Higher")).astype(int),
        "ParentsHighestEducation": np.where(m_lvl.map(rank) >= f_lvl.map(rank), m_lvl, f_lvl),
        "CourseName": raw["Course"].map(courses.set_index("course_code")["course_name"]),
        "School": raw["Course"].map(courses.set_index("course_code")["school"]),
        "AttendanceType": raw.iloc[:, 4].map({1: "Daytime", 0: "Evening"}),
        "ApplicationModeGroup": raw["Application mode"].map(modes.set_index("mode_code")["mode_group"]),
        "ApplicationOrder": raw["Application order"],
        "PrevQualLevel": raw["Previous qualification"].map(prevq.set_index("qualification_code")["education_level"]),
        "PrevQualGrade": raw["Previous qualification (grade)"], "AdmissionGrade": raw["Admission grade"],
        "IsDebtor": raw["Debtor"], "TuitionUpToDate": raw["Tuition fees up to date"],
        "IsScholarship": raw["Scholarship holder"],
        "S1_UnitsCredited": raw[s1 + "(credited)"], "S1_UnitsEnrolled": raw[s1 + "(enrolled)"],
        "S1_UnitsEvaluated": raw[s1 + "(evaluations)"], "S1_UnitsApproved": raw[s1 + "(approved)"],
        "S1_UnitsWithoutEval": raw[s1 + "(without evaluations)"], "S1_AvgGrade": raw[s1 + "(grade)"],
        "UnemploymentRate": raw["Unemployment rate"], "InflationRate": raw["Inflation rate"], "GDP": raw["GDP"],
        "Outcome": raw["Target"],
    })
    df["S1_ApprovalRate"] = df["S1_UnitsApproved"] / df["S1_UnitsEnrolled"].replace(0, np.nan)
    return df

try:
    df = load_from_sql(); SOURCE = "SQL Server dw.vw_ML_Dataset"
except Exception as e:
    print("SQL Server not reachable -> using UCI fallback file.", type(e).__name__)
    df = load_from_uci_fallback(); SOURCE = "UCI CSV fallback"
print("Source:", SOURCE, "| shape:", df.shape)
df.head()

# %% [markdown]
# ## 2. Quick exploration

# %%
print(df["Outcome"].value_counts(), "\n")
print("Dropout rate (all students): {:.1%}".format((df["Outcome"] == "Dropout").mean()))
print("\nMissing values per column (after ETL):")
print(df.isna().sum()[df.isna().sum() > 0])

# %%
fig, axes = plt.subplots(1, 3, figsize=(15, 4))
(df.groupby("TuitionUpToDate")["Outcome"].apply(lambda s: (s == "Dropout").mean())
   .rename({0: "Overdue", 1: "Up to date"}).plot.bar(ax=axes[0], color="#C0504D", title="Dropout rate by tuition status"))
(df.assign(Band=pd.cut(df["S1_ApprovalRate"], [-0.01, 0.25, 0.5, 0.75, 1.0], labels=["0-25%", "25-50%", "50-75%", "75-100%"]))
   .groupby("Band")["Outcome"].apply(lambda s: (s == "Dropout").mean())
   .plot.bar(ax=axes[1], color="#4F81BD", title="Dropout rate by S1 approval rate"))
(df.assign(Age=pd.cut(df["AgeAtEnrollment"], [0, 19, 22, 25, 30, 40, 100]))
   .groupby("Age")["Outcome"].apply(lambda s: (s == "Dropout").mean())
   .plot.bar(ax=axes[2], color="#9BBB59", title="Dropout rate by age at enrollment"))
for a in axes: a.set_ylabel("Dropout rate"); a.tick_params(axis="x", rotation=30)
plt.tight_layout(); save_fig("ml_eda_dropout_drivers.png"); plt.show()

# %% [markdown]
# ## 3. Features, target and train/test split
# * **Target:** `IsDropout` = 1 if the outcome is Dropout, 0 if Graduate.
# * **Input features:** 28 features (21 numeric/flag, 7 categorical), all known at the end of semester 1.
# * `StudentID` and `CourseName` are not used as features. CourseName is represented by `School`, which keeps the model simpler.
# * **Split:** 80% train / 20% test, **stratified** so both sets keep the same dropout ratio.

# %%
NUMERIC = ["AgeAtEnrollment", "ApplicationOrder", "PrevQualGrade", "AdmissionGrade",
           "S1_UnitsCredited", "S1_UnitsEnrolled", "S1_UnitsEvaluated", "S1_UnitsApproved",
           "S1_UnitsWithoutEval", "S1_AvgGrade", "S1_ApprovalRate",
           "UnemploymentRate", "InflationRate", "GDP",
           "IsDisplaced", "HasSpecialNeeds", "IsInternational", "IsFirstGeneration",
           "IsDebtor", "TuitionUpToDate", "IsScholarship"]
CATEGORICAL = ["Gender", "MaritalStatus", "School", "AttendanceType",
               "ApplicationModeGroup", "PrevQualLevel", "ParentsHighestEducation"]

for c in NUMERIC:
    df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)

known = df[df["Outcome"].isin(["Dropout", "Graduate"])].copy()
live  = df[df["Outcome"] == "Enrolled"].copy()
X = known[NUMERIC + CATEGORICAL]
y = (known["Outcome"] == "Dropout").astype(int)

X_train, X_test, y_train, y_test, id_train, id_test = train_test_split(
    X, y, known["StudentID"], test_size=0.20, stratify=y, random_state=RANDOM_STATE)
print(f"Train: {len(X_train)}  Test: {len(X_test)}  Live (enrolled) to score: {len(live)}")
print(f"Dropout share  train={y_train.mean():.1%}  test={y_test.mean():.1%}")

# %% [markdown]
# ## 4. Pre-processing + models
# * Numeric: fill missing values with the **median** (for example the ages the ETL set to NULL), then **standardise** (needed for Logistic Regression).
# * Categorical: fill with the most frequent value, then **one-hot encode**.
# * `class_weight="balanced"`: dropouts are the minority class, and missing a real dropout costs more than a false alarm.

# %%
preprocess = ColumnTransformer([
    ("num", Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]), NUMERIC),
    ("cat", Pipeline([("impute", SimpleImputer(strategy="most_frequent")),
                      ("onehot", OneHotEncoder(handle_unknown="ignore"))]), CATEGORICAL),
])

models = {
    "Logistic Regression": LogisticRegression(max_iter=2000, class_weight="balanced", random_state=RANDOM_STATE),
    "Decision Tree":       DecisionTreeClassifier(max_depth=5, min_samples_leaf=20,
                                                  class_weight="balanced", random_state=RANDOM_STATE),
}

results, fitted = [], {}
for name, clf in models.items():
    pipe = Pipeline([("prep", preprocess), ("model", clf)]).fit(X_train, y_train)
    proba = pipe.predict_proba(X_test)[:, 1]
    pred  = (proba >= 0.5).astype(int)
    fitted[name] = pipe
    results.append({"Model": name,
                    "Accuracy":  accuracy_score(y_test, pred),
                    "Precision": precision_score(y_test, pred),
                    "Recall":    recall_score(y_test, pred),
                    "F1":        f1_score(y_test, pred),
                    "ROC-AUC":   roc_auc_score(y_test, proba)})
results = pd.DataFrame(results).set_index("Model").round(3)
print(results.to_string())
results

# %% [markdown]
# ## 5. Evaluation
# **How to read the metrics:**
# * **Recall:** of the students who really dropped out, the share the model caught. This is the metric that matters most for an early-warning system.
# * **Precision:** of the students the model flagged, the share who really dropped out. It shows how much advisor time goes to false alarms.
# * **ROC-AUC:** how well the model ranks risky students above safe ones (0.5 = random, 1.0 = perfect).

# %%
best_name = results["F1"].idxmax()
best = fitted[best_name]
print("Selected model:", best_name)
fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
ConfusionMatrixDisplay.from_estimator(best, X_test, y_test, display_labels=["Graduate", "Dropout"],
                                      cmap="Blues", ax=axes[0])
axes[0].set_title(f"Confusion matrix – {best_name}")
for name, pipe in fitted.items():
    RocCurveDisplay.from_estimator(pipe, X_test, y_test, name=name, ax=axes[1])
axes[1].plot([0, 1], [0, 1], "k--", lw=1); axes[1].set_title("ROC curves (test set)")
plt.tight_layout(); save_fig("ml_confusion_roc.png"); plt.show()
print(classification_report(y_test, (best.predict_proba(X_test)[:, 1] >= 0.5).astype(int),
                            target_names=["Graduate", "Dropout"]))

# %% [markdown]
# ## 6. What drives dropout? (model interpretation)

# %%
feat_names = fitted["Logistic Regression"].named_steps["prep"].get_feature_names_out()
coefs = pd.Series(fitted["Logistic Regression"].named_steps["model"].coef_[0], index=feat_names)
top = coefs.reindex(coefs.abs().sort_values(ascending=False).index)[:15][::-1]
plt.figure(figsize=(8, 6))
top.plot.barh(color=np.where(top > 0, "#C0504D", "#4F81BD"))
plt.title("Logistic Regression – top 15 drivers\n(red = increases dropout risk, blue = protects)")
plt.tight_layout(); save_fig("ml_top_drivers_logreg.png"); plt.show()

tree = fitted["Decision Tree"].named_steps["model"]
imp = pd.Series(tree.feature_importances_, index=feat_names).sort_values(ascending=False).head(10)
print("Decision Tree – top 10 feature importances:\n", imp.round(3))
plt.figure(figsize=(20, 8))
plot_tree(tree, max_depth=3, feature_names=list(feat_names), class_names=["Graduate", "Dropout"],
          filled=True, rounded=True, fontsize=8)
plt.title("Decision Tree (first 3 levels) – readable rules for advisors"); save_fig("ml_decision_tree.png"); plt.show()

# %% [markdown]
# ## 7. Score the currently enrolled students → risk list for advisors
# Risk bands, from the predicted dropout probability:
# **High** ≥ 0.70 · **Medium** 0.40–0.70 · **Low** < 0.40

# %%
def band(p): return "High" if p >= 0.70 else ("Medium" if p >= 0.40 else "Low")

test_out = pd.DataFrame({"StudentID": id_test.values, "DataSplit": "Test",
                         "ActualOutcome": np.where(y_test.values == 1, "Dropout", "Graduate"),
                         "DropoutProbability": best.predict_proba(X_test)[:, 1]})
live_out = pd.DataFrame({"StudentID": live["StudentID"].values, "DataSplit": "Enrolled",
                         "ActualOutcome": "",
                         "DropoutProbability": best.predict_proba(live[NUMERIC + CATEGORICAL])[:, 1]})
pred = pd.concat([test_out, live_out], ignore_index=True)
pred["PredictedLabel"] = np.where(pred["DropoutProbability"] >= 0.5, "Dropout", "Graduate")
pred["RiskBand"] = pred["DropoutProbability"].apply(band)
pred["ModelName"] = best_name
pred["DropoutProbability"] = pred["DropoutProbability"].round(4)

out_file = os.path.join(OUTPUT_DIR, "dropout_predictions.csv")
pred.to_csv(out_file, index=False)
print("Saved:", out_file, "| rows:", len(pred))
print("\nCurrently enrolled students by risk band:")
print(pred[pred.DataSplit == "Enrolled"]["RiskBand"].value_counts().reindex(["High", "Medium", "Low"]))
pred[pred.DataSplit == "Enrolled"].sort_values("DropoutProbability", ascending=False).head(10)

# %% [markdown]
# ## 8. Business translation – what is the early-warning system worth?
# The financial numbers below are **assumptions** for illustration. Replace them with figures from your institution and state them in the report. The same values are what-if parameters in the Power BI dashboard.

# %%
ANNUAL_TUITION      = 697    # EUR per student per year (assumption: Portuguese public tuition cap)
YEARS_LOST          = 2      # average remaining years of tuition lost per dropout (assumption)
INTERVENTION_COST   = 150    # EUR per flagged student: advisor time + tutoring (assumption)
INTERVENTION_SUCCESS= 0.25   # share of true at-risk students retained by the intervention (assumption)

cm = confusion_matrix(y_test, (best.predict_proba(X_test)[:, 1] >= 0.5).astype(int))
tn, fp, fn, tp = cm.ravel()
flagged = tp + fp
saved_rev = tp * INTERVENTION_SUCCESS * ANNUAL_TUITION * YEARS_LOST
cost = flagged * INTERVENTION_COST
print(f"On the test set ({len(y_test)} students):")
print(f"  Students flagged          : {flagged}  (true dropouts caught: {tp} of {tp+fn})")
print(f"  Intervention cost         : EUR {cost:,.0f}")
print(f"  Tuition revenue retained  : EUR {saved_rev:,.0f}")
print(f"  Net benefit               : EUR {saved_rev - cost:,.0f}")
high = (pred.DataSplit.eq("Enrolled") & pred.RiskBand.eq("High")).sum()
print(f"\nAction: {high} currently enrolled students are High risk -> priority list for academic advisors.")

import json
enrolled_bands = pred[pred.DataSplit == "Enrolled"]["RiskBand"].value_counts()
metrics = {"source": SOURCE, "selected_model": best_name,
           "results": results.reset_index().to_dict(orient="records"),
           "test_size": int(len(y_test)), "confusion": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
           "enrolled_scored": int(len(live)),
           "enrolled_bands": {b: int(enrolled_bands.get(b, 0)) for b in ["High", "Medium", "Low"]},
           "test_flagged": int(flagged), "intervention_cost": float(cost),
           "revenue_retained": float(saved_rev), "net_benefit": float(saved_rev - cost),
           "top_tree_features": imp.round(3).to_dict(),
           "top_logreg_drivers": coefs.reindex(coefs.abs().sort_values(ascending=False).index)[:10].round(3).to_dict()}
with open(os.path.join(OUTPUT_DIR, "model_metrics.json"), "w") as fh:
    json.dump(metrics, fh, indent=2)
print("Saved model_metrics.json")

# %% [markdown]
# ## 9. Conclusions
# *(Write these after running the notebook: fill in the numbers from your own run.)*
# * The selected model is **___**, with recall **___** and ROC-AUC **___** on unseen students.
# * The strongest risk signals were **___**. Expect semester-1 approved units and grade, tuition fees up to date, and scholarship status.
# * **___** currently enrolled students are High risk, so the advising team should contact them first.
# * The predictions are loaded back into SQL Server (`dw.FactDropoutRisk`) by SSIS and shown on the *Early-Warning* page of the Power BI dashboard. This closes the loop: **raw data → ETL → DW → BI → ML → back to BI**.
