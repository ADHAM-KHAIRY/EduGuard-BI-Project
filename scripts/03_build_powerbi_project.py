"""
EduGuard - Power BI project generator
Writes powerbi/EduGuard/ as a Power BI Project (PBIP):
  EduGuard.SemanticModel  (TMDL: tables from SQL Server dw schema, relationships, DAX measures, what-if parameters)
  EduGuard.Report         (PBIR: 5 report pages with visuals)
Open powerbi/EduGuard/EduGuard.pbip in Power BI Desktop, Refresh, then File > Save as > .pbix.

Usage: python scripts/03_build_powerbi_project.py [server]
"""
import json, os, shutil, sys, uuid, hashlib
import pyodbc

SERVER = sys.argv[1] if len(sys.argv) > 1 else "localhost"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "powerbi", "EduGuard")
SM, RP = os.path.join(OUT, "EduGuard.SemanticModel"), os.path.join(OUT, "EduGuard.Report")
BASE_THEME = os.path.join(ROOT, "powerbi", "resources", "CY24SU10.json")

def uid(seed):  # deterministic ids => stable diffs between regenerations
    return str(uuid.UUID(hashlib.md5(seed.encode()).hexdigest()))
def vid(seed):
    return hashlib.md5(seed.encode()).hexdigest()[:20]
def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
def wjson(path, obj):
    write(path, json.dumps(obj, indent=2, ensure_ascii=False))
def q(name):  # TMDL object name quoting
    return name if name.replace("_", "").isalnum() else "'" + name.replace("'", "''") + "'"

# ---------------------------------------------------------------- schema from SQL Server
cn = pyodbc.connect(f"DRIVER={{ODBC Driver 18 for SQL Server}};SERVER={SERVER};DATABASE=EduGuardDW;"
                    "Trusted_Connection=yes;TrustServerCertificate=yes;")
rows = cn.cursor().execute("""SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS
                              WHERE TABLE_SCHEMA='dw' AND TABLE_NAME IN (SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES
                              WHERE TABLE_SCHEMA='dw' AND TABLE_TYPE='BASE TABLE') ORDER BY TABLE_NAME, ORDINAL_POSITION""").fetchall()
tables = {}
for t, c, d in rows:
    tables.setdefault(t, []).append((c, d))
TYPE = {"int": "int64", "tinyint": "int64", "smallint": "int64", "bigint": "int64", "bit": "boolean",
        "decimal": "double", "numeric": "double", "float": "double", "varchar": "string", "nvarchar": "string",
        "datetime2": "dateTime", "datetime": "dateTime", "date": "dateTime"}
HIDDEN_SUFFIX = ("Key",)
SORT_BY = {("DimStudent", "AgeBand"): "AgeBandSort", ("DimOutcome", "Outcome"): "SortOrder",
           ("FactDropoutRisk", "RiskBand"): "RiskBandSort"}
FORMAT = {("FactDropoutRisk", "DropoutProbability"): "0.0%"}

# ---------------------------------------------------------------- measures
PCT, EUR, NUM, DEC1 = "0.0%;-0.0%;0.0%", "€#,0;-€#,0;€#,0", "#,0", "0.0"
M = [  # (folder, name, DAX, format)
 ("1 Core", "Total Students", "COUNTROWS ( FactEnrollment )", NUM),
 ("1 Core", "Dropouts", "CALCULATE ( [Total Students], DimOutcome[Outcome] = \"Dropout\" )", NUM),
 ("1 Core", "Graduates", "CALCULATE ( [Total Students], DimOutcome[Outcome] = \"Graduate\" )", NUM),
 ("1 Core", "Still Enrolled", "CALCULATE ( [Total Students], DimOutcome[Outcome] = \"Enrolled\" )", NUM),
 ("1 Core", "Dropout Rate", "DIVIDE ( [Dropouts], [Total Students] )", PCT),
 ("1 Core", "Graduation Rate", "DIVIDE ( [Graduates], [Total Students] )", PCT),
 ("1 Core", "Dropout Rate (Completed)", "DIVIDE ( [Dropouts], [Dropouts] + [Graduates] )", PCT),
 ("1 Core", "Overall Dropout Rate", "CALCULATE ( [Dropout Rate], REMOVEFILTERS () )", PCT),
 ("1 Core", "Dropout Rate vs Overall (pp)", "( [Dropout Rate] - [Overall Dropout Rate] ) * 100", "+0.0;-0.0;0.0"),
 ("1 Core", "Course Dropout Rank", "IF ( HASONEVALUE ( DimCourse[CourseName] ) && [Total Students] > 0, RANKX ( ALL ( DimCourse[CourseName] ), [Dropout Rate], , DESC, DENSE ) )", NUM),
 ("1 Core", "Avg Admission Grade", "AVERAGE ( FactEnrollment[AdmissionGrade] )", DEC1),
 ("1 Core", "Avg Age at Enrollment", "CALCULATE ( AVERAGE ( DimStudent[AgeAtEnrollment] ), FactEnrollment )", DEC1),
 ("1 Core", "Revenue Lost to Dropout", "[Dropouts] * [Annual Tuition Value] * [Years Lost Value]", EUR),
 ("2 Academic", "Units Enrolled", "SUM ( FactSemesterPerformance[UnitsEnrolled] )", NUM),
 ("2 Academic", "Units Approved", "SUM ( FactSemesterPerformance[UnitsApproved] )", NUM),
 ("2 Academic", "Approval Rate", "DIVIDE ( [Units Approved], [Units Enrolled] )", PCT),
 ("2 Academic", "S1 Approval Rate", "CALCULATE ( [Approval Rate], DimSemester[SemesterKey] = 1 )", PCT),
 ("2 Academic", "S2 Approval Rate", "CALCULATE ( [Approval Rate], DimSemester[SemesterKey] = 2 )", PCT),
 ("2 Academic", "Avg Grade", "AVERAGE ( FactSemesterPerformance[AvgGrade] )", "0.00"),
 ("2 Academic", "Avg Grade S1", "CALCULATE ( [Avg Grade], DimSemester[SemesterKey] = 1 )", "0.00"),
 ("2 Academic", "Avg Grade S2", "CALCULATE ( [Avg Grade], DimSemester[SemesterKey] = 2 )", "0.00"),
 ("2 Academic", "Grade Change S1 to S2", "[Avg Grade S2] - [Avg Grade S1]", "+0.00;-0.00;0.00"),
 ("2 Academic", "Students Failing All S1 Units", "CALCULATE ( DISTINCTCOUNT ( FactSemesterPerformance[StudentKey] ), DimSemester[SemesterKey] = 1, FactSemesterPerformance[UnitsEnrolled] > 0, FactSemesterPerformance[UnitsApproved] = 0 )", NUM),
 ("3 Financial & Social", "Students Fees Overdue", "CALCULATE ( [Total Students], DimFinancialProfile[TuitionUpToDate] = \"No\" )", NUM),
 ("3 Financial & Social", "% Fees Overdue", "DIVIDE ( [Students Fees Overdue], [Total Students] )", PCT),
 ("3 Financial & Social", "Dropout Rate - Fees Overdue", "CALCULATE ( [Dropout Rate], DimFinancialProfile[TuitionUpToDate] = \"No\" )", PCT),
 ("3 Financial & Social", "Dropout Rate - Fees Paid", "CALCULATE ( [Dropout Rate], DimFinancialProfile[TuitionUpToDate] = \"Yes\" )", PCT),
 ("3 Financial & Social", "Dropout Rate - Scholarship", "CALCULATE ( [Dropout Rate], DimFinancialProfile[IsScholarship] = \"Yes\" )", PCT),
 ("3 Financial & Social", "Dropout Rate - No Scholarship", "CALCULATE ( [Dropout Rate], DimFinancialProfile[IsScholarship] = \"No\" )", PCT),
 ("3 Financial & Social", "Dropout Rate - First Gen", "CALCULATE ( [Dropout Rate], DimStudent[IsFirstGeneration] = TRUE () )", PCT),
 ("3 Financial & Social", "Students by Father Education", "CALCULATE ( [Total Students], USERELATIONSHIP ( DimStudent[FatherQualKey], DimParentQualification[ParentQualKey] ) )", NUM),
 ("4 Early Warning", "Enrolled Students Scored", "CALCULATE ( COUNTROWS ( FactDropoutRisk ), FactDropoutRisk[DataSplit] = \"Enrolled\" )", NUM),
 ("4 Early Warning", "High Risk Students", "CALCULATE ( [Enrolled Students Scored], FactDropoutRisk[RiskBand] = \"High\" )", NUM),
 ("4 Early Warning", "Medium Risk Students", "CALCULATE ( [Enrolled Students Scored], FactDropoutRisk[RiskBand] = \"Medium\" )", NUM),
 ("4 Early Warning", "% High Risk", "DIVIDE ( [High Risk Students], [Enrolled Students Scored] )", PCT),
 ("4 Early Warning", "Avg Dropout Probability", "CALCULATE ( AVERAGE ( FactDropoutRisk[DropoutProbability] ), FactDropoutRisk[DataSplit] = \"Enrolled\" )", PCT),
 ("4 Early Warning", "Enrolled Dropout Probability", "CALCULATE ( MAX ( FactDropoutRisk[DropoutProbability] ), FactDropoutRisk[DataSplit] = \"Enrolled\" )", PCT),
 ("4 Early Warning", "Enrolled Risk Band", "CALCULATE ( MAX ( FactDropoutRisk[RiskBand] ), FactDropoutRisk[DataSplit] = \"Enrolled\" )", None),
 ("4 Early Warning", "Expected Dropouts (Enrolled)", "SUMX ( FILTER ( FactDropoutRisk, FactDropoutRisk[DataSplit] = \"Enrolled\" ), FactDropoutRisk[DropoutProbability] )", DEC1),
 ("4 Early Warning", "Revenue at Risk", "[Expected Dropouts (Enrolled)] * [Annual Tuition Value] * [Years Lost Value]", EUR),
 ("4 Early Warning", "Expected Students Retained", "SUMX ( FILTER ( FactDropoutRisk, FactDropoutRisk[DataSplit] = \"Enrolled\" && FactDropoutRisk[RiskBand] = \"High\" ), FactDropoutRisk[DropoutProbability] ) * [Intervention Success Value]", DEC1),
 ("4 Early Warning", "Intervention Cost", "[High Risk Students] * [Intervention Cost Value]", EUR),
 ("4 Early Warning", "Revenue Retained", "[Expected Students Retained] * [Annual Tuition Value] * [Years Lost Value]", EUR),
 ("4 Early Warning", "Net Benefit of Early Warning", "[Revenue Retained] - [Intervention Cost]", EUR),
 ("4 Early Warning", "ROI of Early Warning", "DIVIDE ( [Net Benefit of Early Warning], [Intervention Cost] )", PCT),
 ("5 Model Quality", "Test Students", "CALCULATE ( COUNTROWS ( FactDropoutRisk ), FactDropoutRisk[DataSplit] = \"Test\" )", NUM),
 ("5 Model Quality", "Correct Predictions", "CALCULATE ( COUNTROWS ( FactDropoutRisk ), FILTER ( FactDropoutRisk, FactDropoutRisk[DataSplit] = \"Test\" && FactDropoutRisk[PredictedLabel] = FactDropoutRisk[ActualOutcome] ) )", NUM),
 ("5 Model Quality", "Model Accuracy", "DIVIDE ( [Correct Predictions], [Test Students] )", PCT),
 ("5 Model Quality", "True Positives", "CALCULATE ( COUNTROWS ( FactDropoutRisk ), FactDropoutRisk[DataSplit] = \"Test\", FactDropoutRisk[ActualOutcome] = \"Dropout\", FactDropoutRisk[PredictedLabel] = \"Dropout\" )", NUM),
 ("5 Model Quality", "Actual Dropouts (Test)", "CALCULATE ( COUNTROWS ( FactDropoutRisk ), FactDropoutRisk[DataSplit] = \"Test\", FactDropoutRisk[ActualOutcome] = \"Dropout\" )", NUM),
 ("5 Model Quality", "Model Recall", "DIVIDE ( [True Positives], [Actual Dropouts (Test)] )", PCT),
 ("6 Labels", "Model Name", "SELECTEDVALUE ( FactDropoutRisk[ModelName], \"-\" )", None),
 ("6 Labels", "Page Title Overview", "\"Student Outcomes - \" & IF ( ISFILTERED ( DimCourse[School] ), SELECTEDVALUE ( DimCourse[School], \"Multiple schools\" ), \"All schools\" )", None),
]
PARAMS = [  # name, min, max, step, default, format  (slicer labels in PARAM_LABEL)
 ("Annual Tuition", 300, 2000, 50, 697, EUR), ("Years Lost", 1, 3, 1, 2, NUM),
 ("Intervention Cost", 0, 500, 25, 150, EUR), ("Intervention Success", 0, 0.6, 0.05, 0.25, "0%")]

PARAM_LABEL = {"Annual Tuition": "Tuition per year", "Years Lost": "Years of tuition lost",
               "Intervention Cost": "Cost per intervention", "Intervention Success": "Success rate"}

# ---------------------------------------------------------------- semantic model (TMDL)
if os.path.exists(OUT):
    shutil.rmtree(OUT)
D = os.path.join(SM, "definition")
write(os.path.join(D, "database.tmdl"), "database\n\tcompatibilityLevel: 1567\n")
write(os.path.join(D, "expressions.tmdl"),
      f'expression Server = "{SERVER}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
      f'\tlineageTag: {uid("p-server")}\n\n\tannotation PBI_ResultType = Text\n\n'
      'expression Database = "EduGuardDW" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
      f'\tlineageTag: {uid("p-db")}\n\n\tannotation PBI_ResultType = Text\n')

table_names = sorted(tables)
for t in table_names:
    L = [f"table {t}", f"\tlineageTag: {uid('t'+t)}", ""]
    for c, d in tables[t]:
        L.append(f"\tcolumn {q(c)}")
        L.append(f"\t\tdataType: {TYPE[d]}")
        if c.endswith(HIDDEN_SUFFIX) or c.endswith("Sort") or c in ("SortOrder", "LoadedAt"):
            L.append("\t\tisHidden")
        if (t, c) in FORMAT:
            L.append(f"\t\tformatString: {FORMAT[(t, c)]}")
        L += [f"\t\tlineageTag: {uid('c'+t+c)}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {c}"]
        if (t, c) in SORT_BY:
            L.append(f"\t\tsortByColumn: {SORT_BY[(t, c)]}")
        L += ["", "\t\tannotation SummarizationSetBy = Automatic", ""]
    if t == "FactEnrollment":
        L += ["\tcolumn 'Admission Grade Band' = IF ( ISBLANK ( FactEnrollment[AdmissionGrade] ), \"Unknown\", FORMAT ( FLOOR ( FactEnrollment[AdmissionGrade], 10 ), \"0\" ) & \"-\" & FORMAT ( FLOOR ( FactEnrollment[AdmissionGrade], 10 ) + 9, \"0\" ) )",
              "\t\tdataType: string", f"\t\tlineageTag: {uid('cband')}", "\t\tsummarizeBy: none", "\t\tsortByColumn: 'Admission Grade Band Sort'", "",
              "\t\tannotation SummarizationSetBy = Automatic", "",
              "\tcolumn 'Admission Grade Band Sort' = IF ( ISBLANK ( FactEnrollment[AdmissionGrade] ), 999, FLOOR ( FactEnrollment[AdmissionGrade], 10 ) )",
              "\t\tdataType: double", "\t\tisHidden", f"\t\tlineageTag: {uid('cbandsort')}", "\t\tsummarizeBy: none", "",
              "\t\tannotation SummarizationSetBy = Automatic", ""]
    L += [f"\tpartition {t} = m", "\t\tmode: import", "\t\tsource =", "\t\t\t\tlet",
          "\t\t\t\t    Source = Sql.Database(Server, Database),",
          f"\t\t\t\t    Data = Source{{[Schema=\"dw\",Item=\"{t}\"]}}[Data]", "\t\t\t\tin", "\t\t\t\t    Data", "",
          "\tannotation PBI_NavigationStepName = Navigation", "", "\tannotation PBI_ResultType = Table", ""]
    write(os.path.join(D, "tables", f"{t}.tmdl"), "\n".join(L))

L = ["table _Measures", f"\tlineageTag: {uid('measures')}", ""]
for folder, name, dax, fmt in M:
    L.append(f"\tmeasure {q(name)} = {dax}")
    if fmt:
        L.append(f"\t\tformatString: {fmt}")
    L += [f"\t\tdisplayFolder: {folder}", f"\t\tlineageTag: {uid('m'+name)}", ""]
L += ["\tcolumn Value", "\t\tdataType: int64", "\t\tisHidden", "\t\tformatString: 0", f"\t\tlineageTag: {uid('mval')}",
      "\t\tsummarizeBy: none", "\t\tisNameInferred", "\t\tsourceColumn: [Value]", "",
      "\tpartition _Measures = calculated", "\t\tmode: import", "\t\tsource = {0}", ""]
write(os.path.join(D, "tables", "_Measures.tmdl"), "\n".join(L))

for name, lo, hi, step, default, fmt in PARAMS:
    dtype = "double" if isinstance(step, float) else "int64"
    L = [f"table {q(name)}", f"\tlineageTag: {uid('pt'+name)}", "",
         f"\tmeasure {q(name + ' Value')} = SELECTEDVALUE ( {q(name)}[{name}], {default} )", f"\t\tformatString: {fmt}",
         f"\t\tlineageTag: {uid('pm'+name)}", "",
         f"\tcolumn {q(name)}", f"\t\tdataType: {dtype}", f"\t\tformatString: {fmt}", f"\t\tlineageTag: {uid('pc'+name)}",
         "\t\tsummarizeBy: none", f"\t\tsourceColumn: [{name}]", "", "\t\textendedProperty ParameterMetadata =",
         "\t\t\t\t{", "\t\t\t\t  \"version\": 0", "\t\t\t\t}", "",
         "\t\tannotation SummarizationSetBy = User", "",
         f"\tpartition {q(name)} = calculated", "\t\tmode: import",
         f"\t\tsource = SELECTCOLUMNS ( GENERATESERIES ( {lo}, {hi}, {step} ), \"{name}\", [Value] )", ""]
    write(os.path.join(D, "tables", f"{name}.tmdl"), "\n".join(L))

REL = [("FactEnrollment.StudentKey", "DimStudent.StudentKey", True), ("FactEnrollment.CourseKey", "DimCourse.CourseKey", True),
       ("FactEnrollment.ApplicationModeKey", "DimApplicationMode.ApplicationModeKey", True),
       ("FactEnrollment.PrevQualKey", "DimPrevQualification.PrevQualKey", True),
       ("FactEnrollment.FinancialProfileKey", "DimFinancialProfile.FinancialProfileKey", True),
       ("FactEnrollment.OutcomeKey", "DimOutcome.OutcomeKey", True),
       ("FactSemesterPerformance.StudentKey", "DimStudent.StudentKey", True), ("FactSemesterPerformance.SemesterKey", "DimSemester.SemesterKey", True),
       ("FactSemesterPerformance.CourseKey", "DimCourse.CourseKey", True), ("FactSemesterPerformance.OutcomeKey", "DimOutcome.OutcomeKey", True),
       ("FactDropoutRisk.StudentKey", "DimStudent.StudentKey", True), ("FactDropoutRisk.CourseKey", "DimCourse.CourseKey", True),
       ("DimStudent.NationalityKey", "DimNationality.NationalityKey", True),
       ("DimStudent.MotherQualKey", "DimParentQualification.ParentQualKey", True),
       ("DimStudent.FatherQualKey", "DimParentQualification.ParentQualKey", False)]
L = []
for f, t, active in REL:
    L.append(f"relationship {uid('r'+f+t)}")
    if not active:
        L.append("\tisActive: false")
    L += [f"\tfromColumn: {f}", f"\ttoColumn: {t}", ""]
write(os.path.join(D, "relationships.tmdl"), "\n".join(L))

all_tables = table_names + ["_Measures"] + [p[0] for p in PARAMS]
write(os.path.join(D, "model.tmdl"), "\n".join(
    ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tdiscourageImplicitMeasures",
     "\tsourceQueryCulture: en-US", "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
     "annotation __PBI_TimeIntelligenceEnabled = 0", "",
     "annotation PBI_QueryOrder = " + json.dumps(["Server", "Database"] + table_names), ""] +
    [f"ref table {q(t)}" for t in all_tables]) + "\n")
wjson(os.path.join(SM, "definition.pbism"), {"version": "4.1", "settings": {}})
wjson(os.path.join(SM, ".platform"), {"$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
      "metadata": {"type": "SemanticModel", "displayName": "EduGuard"}, "config": {"version": "2.0", "logicalId": uid("sm")}})

# ---------------------------------------------------------------- report (PBIR)
VC_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/1.5.0/schema.json"
lit = lambda v: {"expr": {"Literal": {"Value": v}}}

def fld(spec):
    """'M:Name' measure in _Measures, 'Table.Column' column, 'P:Param' what-if column."""
    if spec.startswith("M:"):
        return "Measure", "_Measures", spec[2:]
    if spec.startswith("P:"):
        return "Column", spec[2:], spec[2:]
    t, c = spec.split(".", 1)
    return "Column", t, c

def proj(spec):
    kind, ent, prop = fld(spec)
    return {"field": {kind: {"Expression": {"SourceRef": {"Entity": ent}}, "Property": prop}},
            "queryRef": f"{ent}.{prop}", "nativeQueryRef": prop}

CARTESIAN = {"clusteredBarChart", "clusteredColumnChart", "barChart", "columnChart", "lineChart",
             "hundredPercentStackedBarChart", "scatterChart"}

class Page:
    def __init__(self, key, title):
        self.key, self.title, self.name, self.visuals = key, title, vid("page" + key), []
    def add(self, vtype, x, y, w, h, roles=None, title=None, sort=None, objects=None, extra_container=None):
        name = vid(f"{self.key}-{len(self.visuals)}-{vtype}")
        v = {"visualType": vtype}
        if roles:
            v["query"] = {"queryState": {r: {"projections": [proj(s) for s in specs]} for r, specs in roles.items()}}
            if sort:
                spec, direction = sort
                kind, ent, prop = fld(spec)
                v["query"]["sortDefinition"] = {"sort": [{"field": {kind: {"Expression": {"SourceRef": {"Entity": ent}}, "Property": prop}},
                                                          "direction": direction}]}
        if vtype in CARTESIAN:
            objects = dict(objects or {})
            objects.setdefault("categoryAxis", [{"properties": {"showAxisTitle": lit("false")}}])
            objects.setdefault("valueAxis", [{"properties": {"showAxisTitle": lit("false")}}])
        if objects:
            v["objects"] = objects
        vco = {}
        if title:
            vco["title"] = [{"properties": {"show": lit("true"), "text": lit("'" + title.replace("'", "''") + "'")}}]
        if extra_container:
            vco.update(extra_container)
        if vco:
            v["visualContainerObjects"] = vco
        z = len(self.visuals) * 1000
        self.visuals.append({"$schema": VC_SCHEMA, "name": name,
                             "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z}, "visual": v})
    def text(self, x, y, w, h, txt, size="20pt", color="#1F2D3D", bold=True):
        run = {"value": txt, "textStyle": {"fontSize": size, "color": color}}
        if bold:
            run["textStyle"]["fontWeight"] = "bold"
        self.add("textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": [{"textRuns": [run]}]}}]},
                 extra_container={"background": [{"properties": {"show": lit("false")}}]})
    def slicer(self, x, y, w, spec, title):
        self.add("slicer", x, y, w, 70, {"Values": [spec]}, title=title,
                 objects={"data": [{"properties": {"mode": lit("'Dropdown'")}}],
                          "header": [{"properties": {"show": lit("false")}}]})
    def cards(self, y, specs, x0=20, total_w=1240, h=96, font=None):
        n, gap = len(specs), 10
        w = (total_w - gap * (n - 1)) // n
        for i, s in enumerate(specs):
            obj = {"labels": [{"properties": {"fontSize": lit(f"{font}D")}}]} if font else None
            self.add("card", x0 + i * (w + gap), y, w, h, {"Values": [s]}, objects=obj)

def standard_header(p, subtitle):
    p.text(20, 4, 880, 54, p.title)
    p.text(20, 52, 880, 36, subtitle, size="11pt", color="#4A5A6A", bold=False)
    p.slicer(940, 8, 160, "DimCourse.School", "School")
    p.slicer(1105, 8, 155, "DimStudent.Gender", "Gender")

pages = []
p = Page("overview", "Executive Overview"); pages.append(p)
standard_header(p, "How big is the dropout problem, and where is it concentrated?")
p.slicer(940, 76, 160, "FactEnrollment.AttendanceType", "Attendance")
p.slicer(1105, 76, 155, "DimStudent.AgeBand", "Age band")
p.cards(150, ["M:Total Students", "M:Dropout Rate", "M:Graduation Rate", "M:Still Enrolled", "M:Revenue Lost to Dropout"])
p.add("donutChart", 20, 256, 360, 450, {"Category": ["DimOutcome.Outcome"], "Y": ["M:Total Students"]}, title="Students by outcome")
p.add("clusteredBarChart", 390, 256, 470, 450, {"Category": ["DimCourse.CourseName"], "Y": ["M:Dropout Rate"]},
      title="Dropout rate by course", sort=("M:Dropout Rate", "Descending"))
p.add("hundredPercentStackedBarChart", 870, 256, 390, 450, {"Category": ["DimCourse.School"], "Series": ["DimOutcome.Outcome"], "Y": ["M:Total Students"]},
      title="Outcome mix by school")

p = Page("academic", "Academic Performance"); pages.append(p)
standard_header(p, "Does early academic struggle predict dropout?")
p.cards(80, ["M:S1 Approval Rate", "M:S2 Approval Rate", "M:Avg Grade S1", "M:Avg Grade S2", "M:Students Failing All S1 Units"])
p.add("clusteredColumnChart", 20, 186, 400, 260, {"Category": ["DimOutcome.Outcome"], "Y": ["M:S1 Approval Rate", "M:S2 Approval Rate"]},
      title="Units approved (%) by outcome, semester 1 vs 2")
p.add("lineChart", 20, 456, 400, 250, {"Category": ["DimSemester.SemesterName"], "Y": ["M:Avg Grade"], "Series": ["DimOutcome.Outcome"]},
      title="Average grade by semester and outcome")
p.add("scatterChart", 430, 186, 420, 520, {"Category": ["DimCourse.CourseName"], "X": ["M:Avg Grade S1"], "Y": ["M:Dropout Rate"], "Size": ["M:Total Students"]},
      title="Courses: S1 grade vs dropout rate (size = students)")
p.add("tableEx", 860, 186, 400, 520, {"Values": ["DimCourse.CourseName", "M:Total Students", "M:S1 Approval Rate", "M:Dropout Rate", "M:Course Dropout Rank"]},
      title="Course scorecard", sort=("M:Dropout Rate", "Descending"))

p = Page("financial", "Financial & Social Factors"); pages.append(p)
standard_header(p, "Who is vulnerable outside the classroom?")
p.cards(80, ["M:Dropout Rate - Fees Overdue", "M:Dropout Rate - Fees Paid", "M:Dropout Rate - Scholarship", "M:Dropout Rate - No Scholarship", "M:Dropout Rate - First Gen"])
p.add("clusteredBarChart", 20, 186, 400, 260, {"Category": ["DimFinancialProfile.FinancialStatus"], "Y": ["M:Dropout Rate"]},
      title="Dropout rate by financial status", sort=("M:Dropout Rate", "Descending"))
p.add("clusteredColumnChart", 430, 186, 410, 260, {"Category": ["DimStudent.AgeBand"], "Y": ["M:Dropout Rate"]}, title="Dropout rate by age at enrollment")
p.add("clusteredColumnChart", 850, 186, 410, 260, {"Category": ["DimStudent.ParentsHighestEducation"], "Y": ["M:Dropout Rate"]},
      title="Dropout rate by parents' highest education")
p.add("lineChart", 20, 456, 620, 250, {"Category": ["FactEnrollment.UnemploymentRate"], "Y": ["M:Dropout Rate"]},
      title="Dropout rate by unemployment rate at entry (%)")
p.add("clusteredBarChart", 650, 456, 610, 250, {"Category": ["DimNationality.Region"], "Y": ["M:Dropout Rate"], "Tooltips": ["M:Total Students"]},
      title="Dropout rate by student origin", sort=("M:Dropout Rate", "Descending"))

p = Page("admissions", "Admissions"); pages.append(p)
standard_header(p, "Can we see risk at the door?")
p.cards(80, ["M:Total Students", "M:Avg Admission Grade", "M:Avg Age at Enrollment", "M:Dropout Rate"])
p.add("clusteredColumnChart", 20, 186, 400, 260, {"Category": ["FactEnrollment.ApplicationOrder"], "Y": ["M:Dropout Rate"]},
      title="Dropout rate by application order (preference rank)")
p.add("clusteredBarChart", 430, 186, 410, 260, {"Category": ["DimApplicationMode.ModeGroup"], "Y": ["M:Dropout Rate"]},
      title="Dropout rate by application route", sort=("M:Dropout Rate", "Descending"))
p.add("clusteredBarChart", 850, 186, 410, 260, {"Category": ["DimPrevQualification.EducationLevel"], "Y": ["M:Dropout Rate"]},
      title="Dropout rate by previous qualification", sort=("M:Dropout Rate", "Descending"))
p.add("columnChart", 20, 456, 1240, 250, {"Category": ["FactEnrollment.Admission Grade Band"], "Series": ["DimOutcome.Outcome"], "Y": ["M:Total Students"]},
      title="Students by admission grade band and outcome")

p = Page("warning", "Early-Warning System (ML)"); pages.append(p)
p.text(20, 4, 880, 54, p.title)
p.text(20, 52, 880, 36, "Who should advisors call this week? (risk scores for currently enrolled students)", size="11pt", color="#4A5A6A", bold=False)
p.slicer(940, 8, 160, "DimCourse.School", "School")
p.slicer(1105, 8, 155, "FactDropoutRisk.RiskBand", "Risk band")
p.cards(80, ["M:Enrolled Students Scored", "M:High Risk Students", "M:% High Risk", "M:Revenue at Risk", "M:Net Benefit of Early Warning", "M:ROI of Early Warning"])
p.cards(186, ["M:Model Accuracy", "M:Model Recall"], x0=20, total_w=250, h=80, font=22)
p.cards(186, ["M:Model Name"], x0=280, total_w=140, h=80, font=12)
p.add("barChart", 20, 276, 400, 430, {"Category": ["DimCourse.CourseName"], "Series": ["FactDropoutRisk.RiskBand"], "Y": ["M:Enrolled Students Scored"]},
      title="Enrolled students by course and risk band", sort=("M:Enrolled Students Scored", "Descending"))
p.add("tableEx", 430, 186, 600, 520, {"Values": ["DimStudent.StudentID", "DimCourse.CourseName", "M:Enrolled Dropout Probability", "M:Enrolled Risk Band", "M:S1 Approval Rate"]},
      title="Advisor action list (sorted by dropout probability)", sort=("M:Enrolled Dropout Probability", "Descending"),
      objects={"total": [{"properties": {"totals": lit("false")}}]})
for i, (name, *_rest) in enumerate(PARAMS):
    p.slicer(1040, 186 + i * 88, 220, f"P:{name}", PARAM_LABEL[name])

for p in pages:
    base = os.path.join(RP, "definition", "pages", p.name)
    wjson(os.path.join(base, "page.json"), {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/1.3.0/schema.json",
          "name": p.name, "displayName": p.title, "displayOption": "FitToPage", "height": 720, "width": 1280})
    for v in p.visuals:
        wjson(os.path.join(base, "visuals", v["name"], "visual.json"), v)
wjson(os.path.join(RP, "definition", "pages", "pages.json"), {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.0.0/schema.json",
    "pageOrder": [p.name for p in pages], "activePageName": pages[0].name})
wjson(os.path.join(RP, "definition", "version.json"), {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
wjson(os.path.join(RP, "definition", "report.json"), {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/1.2.0/schema.json",
    "themeCollection": {"baseTheme": {"name": "CY24SU10", "reportVersionAtImport": "5.61", "type": "SharedResources"},
                        "customTheme": {"name": "EduGuard_theme.json", "reportVersionAtImport": "5.61", "type": "RegisteredResources"}},
    "layoutOptimization": "None",
    "resourcePackages": [
        {"name": "RegisteredResources", "type": "RegisteredResources",
         "items": [{"name": "EduGuard_theme.json", "path": "EduGuard_theme.json", "type": "CustomTheme"}]},
        {"name": "SharedResources", "type": "SharedResources",
         "items": [{"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": "BaseTheme"}]}],
    "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True,
                 "allowChangeFilterTypes": True, "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True}})
os.makedirs(os.path.join(RP, "StaticResources", "SharedResources", "BaseThemes"), exist_ok=True)
shutil.copy(BASE_THEME, os.path.join(RP, "StaticResources", "SharedResources", "BaseThemes", "CY24SU10.json"))
os.makedirs(os.path.join(RP, "StaticResources", "RegisteredResources"), exist_ok=True)
shutil.copy(os.path.join(ROOT, "powerbi", "EduGuard_theme.json"), os.path.join(RP, "StaticResources", "RegisteredResources", "EduGuard_theme.json"))
wjson(os.path.join(RP, "definition.pbir"), {"version": "4.0", "datasetReference": {"byPath": {"path": "../EduGuard.SemanticModel"}}})
wjson(os.path.join(RP, ".platform"), {"$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
      "metadata": {"type": "Report", "displayName": "EduGuard"}, "config": {"version": "2.0", "logicalId": uid("rp")}})
wjson(os.path.join(OUT, "EduGuard.pbip"), {"version": "1.0", "artifacts": [{"report": {"path": "EduGuard.Report"}}],
                                          "settings": {"enableAutoRecovery": True}})
write(os.path.join(OUT, ".gitignore"), "**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
n_vis = sum(len(p.visuals) for p in pages)
print(f"Wrote {OUT}\n  {len(all_tables)} tables, {len(M) + len(PARAMS)} measures, {len(REL)} relationships, {len(pages)} pages, {n_vis} visuals")
