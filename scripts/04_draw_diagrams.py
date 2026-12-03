"""Draws the report diagrams: star schema (docs/img/star_schema.png) and ETL pipeline (docs/img/etl_pipeline.png)."""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "img")
FACT, DIM, SNOW, EDGE = "#C0392B", "#2E86AB", "#16A085", "#7F8C8D"

def box(ax, x, y, w, h, title, lines, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc="white", ec=color, lw=2))
    ax.add_patch(FancyBboxPatch((x, y + h - 0.42), w, 0.42, boxstyle="round,pad=0.02,rounding_size=0.08", fc=color, ec=color, lw=2))
    ax.text(x + w / 2, y + h - 0.21, title, ha="center", va="center", color="white", fontsize=10, weight="bold")
    for i, t in enumerate(lines):
        ax.text(x + 0.1, y + h - 0.68 - i * 0.27, t, ha="left", va="center", fontsize=7.5, color="#1F2D3D")
    return (x + w / 2, y + h / 2)

def link(ax, a, b, style="-"):
    ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="-|>", color=EDGE, lw=1.3, linestyle=style, shrinkA=40, shrinkB=40))

# ---------------- star schema
fig, ax = plt.subplots(figsize=(16, 10)); ax.set_xlim(0, 16); ax.set_ylim(0, 10.9); ax.axis("off")
fe = box(ax, 6.2, 4.0, 3.4, 2.6, "FactEnrollment", ["grain: 1 row / student", "AdmissionGrade, PrevQualGrade", "ApplicationOrder, AttendanceType", "Unemployment, Inflation, GDP", "IsDropout", "+ 6 foreign keys"], FACT)
fs = box(ax, 11.2, 4.0, 3.4, 2.3, "FactSemesterPerformance", ["grain: student x semester", "Units credited/enrolled/", "evaluated/approved", "AvgGrade, UnitsWithoutEval"], FACT)
fr = box(ax, 1.2, 4.0, 3.4, 2.3, "FactDropoutRisk", ["grain: 1 row / scored student", "DropoutProbability", "PredictedLabel, RiskBand", "DataSplit, ModelName"], FACT)
st = box(ax, 6.2, 7.3, 3.4, 2.4, "DimStudent", ["Gender, Age, AgeBand", "MaritalStatus", "IsFirstGeneration (derived)", "ParentsHighestEducation", "Displaced, SpecialNeeds, Intl."], DIM)
co = box(ax, 11.2, 7.6, 3.0, 1.7, "DimCourse", ["17 courses", "School (6 groups)"], DIM)
oc = box(ax, 11.2, 1.0, 3.0, 1.7, "DimOutcome", ["Dropout / Enrolled / Graduate", "IsDropout, IsFinal"], DIM)
sm = box(ax, 14.6 - 0.1, 4.4, 1.35, 1.5, "DimSemester", ["1st / 2nd"], DIM)
am = box(ax, 3.4, 0.6, 2.8, 1.6, "DimApplicationMode", ["18 modes", "ModeGroup"], DIM)
pq = box(ax, 6.6, 0.6, 2.8, 1.6, "DimPrevQualification", ["17 qualifications", "EducationLevel"], DIM)
fp = box(ax, 0.2, 0.6, 2.9, 1.9, "DimFinancialProfile", ["junk dimension (8 + Unknown)", "Debtor x FeesUpToDate", "x Scholarship -> status"], DIM)
na = box(ax, 1.4, 7.8, 2.8, 1.5, "DimNationality", ["21 nationalities", "Region"], SNOW)
pa = box(ax, 3.2, 6.1 + 0.3, 2.6, 1.3, "DimParentQualification", ["34 codes, Level, Rank"], SNOW)
for d in (st, co, am, pq, fp, oc):
    link(ax, fe, d)
for d in (st, co, oc, sm):
    link(ax, fs, d)
for d in (st, co):
    link(ax, fr, d)
link(ax, st, na); link(ax, st, pa); link(ax, st, (pa[0] + 0.3, pa[1] - 0.2), style="--")
ax.text(0.2, 10.65, "EduGuardDW - star schema with snowflaked student lookups", fontsize=14, weight="bold", color="#1F2D3D")
ax.text(0.2, 10.3, "red = fact, blue = dimension, green = snowflake; arrows = many-to-one; dashed = inactive (father's qualification)", fontsize=9, color="#4A5A6A")
fig.savefig(os.path.join(OUT, "star_schema.png"), dpi=150, bbox_inches="tight"); plt.close(fig)

# ---------------- ETL pipeline
fig, ax = plt.subplots(figsize=(16, 5.2)); ax.set_xlim(0, 16); ax.set_ylim(0, 5.2); ax.axis("off")
steps = [
    (0.2, "10 raw files", ["registry, admissions (;),", "academic (long), finance,", "outcomes + 5 ref files"], "#7F8C8D"),
    (2.9, "SSIS: Truncate", ["Execute SQL Task", "staging + rejects"], "#8E44AD"),
    (5.6, "SSIS: Seq 1", ["5 reference", "data flows"], "#8E44AD"),
    (8.3, "SSIS: Seq 2", ["5 cleaning data flows", "DC > Multicast > Lookup", "> CS > Sort > OLE DB"], "#8E44AD"),
    (11.0, "Load DW", ["usp_LoadDimensions", "usp_LoadFacts"], "#2E86AB"),
    (13.7, "Consumers", ["Power BI (5 pages)", "ML notebook -> preds", "-> SSIS pkg 2 -> DW"], "#C0392B"),
]
prev = None
for x, t, lines, c in steps:
    p = box(ax, x, 1.4, 2.2, 2.4, t, lines, c)
    if prev:
        ax.annotate("", xy=(x - 0.05, 2.6), xytext=(prev + 0.05, 2.6), arrowprops=dict(arrowstyle="-|>", color=EDGE, lw=2))
    prev = x + 2.2
ax.text(0.2, 4.75, "EduGuard ETL - control flow of EduGuard_ETL.dtsx", fontsize=14, weight="bold", color="#1F2D3D")
ax.text(0.2, 0.7, "Every data-quality fix and rejected row is written to etl.RejectedRows; row counts per step to etl.LoadLog.", fontsize=10, color="#4A5A6A")
fig.savefig(os.path.join(OUT, "etl_pipeline.png"), dpi=150, bbox_inches="tight"); plt.close(fig)
print("diagrams written")
