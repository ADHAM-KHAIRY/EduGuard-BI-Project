// =====================================================================
//  EduGuard - SSIS package generator
//  Builds EduGuard_ETL.dtsx and EduGuard_LoadPredictions.dtsx with the
//  SSIS object model (Microsoft.SqlServer.ManagedDTS / DTSPipelineWrap),
//  i.e. exactly the packages described in ssis/SSIS_Build_Guide.md.
//  The generated .dtsx files open and run normally in Visual Studio (SSDT).
//
//  Build & run: powershell -ExecutionPolicy Bypass -File ssis\generator\build.ps1
//  Usage: BuildPackages.exe <projectRoot> <sqlServer>
// =====================================================================
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using Microsoft.SqlServer.Dts.Runtime;
using Microsoft.SqlServer.Dts.Pipeline.Wrapper;
using RW = Microsoft.SqlServer.Dts.Runtime.Wrapper;

class Col
{
    public string Name, Expr; public RW.DataType Type; public int Len, Prec, Scale;
    public Col(string name, string type, string expr)
    {
        Name = name; Expr = expr;
        // type spec: "W10" (DT_WSTR 10), "I4", "UI1", "BOOL", "N5,1" (DT_NUMERIC 5,1)
        if (type.StartsWith("W")) { Type = RW.DataType.DT_WSTR; Len = int.Parse(type.Substring(1)); }
        else if (type == "I4") Type = RW.DataType.DT_I4;
        else if (type == "UI1") Type = RW.DataType.DT_UI1;
        else if (type == "BOOL") Type = RW.DataType.DT_BOOL;
        else if (type.StartsWith("N")) { Type = RW.DataType.DT_NUMERIC; var p = type.Substring(1).Split(','); Prec = int.Parse(p[0]); Scale = int.Parse(p[1]); }
        else throw new ArgumentException(type);
    }
    public string Cast()
    {
        switch (Type)
        {
            case RW.DataType.DT_WSTR: return "(DT_WSTR," + Len + ")";
            case RW.DataType.DT_I4: return "(DT_I4)";
            case RW.DataType.DT_UI1: return "(DT_UI1)";
            case RW.DataType.DT_BOOL: return "(DT_BOOL)";
            default: return "(DT_NUMERIC," + Prec + "," + Scale + ")";
        }
    }
}

class Rule { public string Condition, Reason; public Rule(string c, string r) { Condition = c; Reason = r; } }

class Builder
{
    static string Root, Server, DataFolder, OutDir;
    const string CompFF = "Microsoft.FlatFileSource", CompDC = "Microsoft.DerivedColumn", CompCS = "Microsoft.ConditionalSplit",
                 CompSort = "Microsoft.Sort", CompDest = "Microsoft.OLEDBDestination", CompLkp = "Microsoft.Lookup",
                 CompMC = "Microsoft.Multicast";

    static int Main(string[] args)
    {
        Root = Path.GetFullPath(args.Length > 0 ? args[0] : ".");
        Server = args.Length > 1 ? args[1] : "localhost";
        DataFolder = Path.Combine(Root, "data") + "\\";
        OutDir = Path.Combine(Root, "ssis", "EduGuard_SSIS");
        Directory.CreateDirectory(OutDir);
        try
        {
            BuildEtl();
            BuildPredictions();
            return 0;
        }
        catch (Exception ex) { Console.Error.WriteLine("ERROR: " + ex); return 1; }
    }

    // ------------------------------------------------------------------ package-level helpers
    static Package NewPackage(string name, string description)
    {
        var p = new Package();
        p.Name = name; p.Description = description;
        p.ProtectionLevel = DTSProtectionLevel.DontSaveSensitive;
        p.Variables.Add("DataFolder", false, "User", DataFolder);
        return p;
    }

    static ConnectionManager OleDb(Package p)
    {
        var cm = p.Connections.Add("OLEDB");
        cm.Name = "CM_EduGuardDW";
        cm.ConnectionString = "Data Source=" + Server + ";Initial Catalog=EduGuardDW;Provider=MSOLEDBSQL19;" +
                              "Integrated Security=SSPI;Use Encryption for Data=Optional;Trust Server Certificate=True;Auto Translate=False;";
        return cm;
    }

    static ConnectionManager FlatFile(Package p, string name, string relPath, char delim)
    {
        string full = Path.Combine(DataFolder, relPath);
        string header = File.ReadAllLines(full)[0];
        string[] cols = SplitHeader(header, delim);
        string rowDelim = DetectRowDelimiter(full);

        var cm = p.Connections.Add("FLATFILE");
        cm.Name = name;
        cm.ConnectionString = full;
        cm.Properties["Format"].SetValue(cm, "Delimited");
        cm.Properties["ColumnNamesInFirstDataRow"].SetValue(cm, true);
        cm.Properties["CodePage"].SetValue(cm, 65001);
        cm.Properties["Unicode"].SetValue(cm, false);
        cm.Properties["TextQualifier"].SetValue(cm, "\"");
        cm.Properties["HeaderRowDelimiter"].SetValue(cm, rowDelim);
        var ff = (RW.IDTSConnectionManagerFlatFile100)cm.InnerObject;
        for (int i = 0; i < cols.Length; i++)
        {
            var c = ff.Columns.Add();
            c.ColumnType = "Delimited";
            c.ColumnDelimiter = (i == cols.Length - 1) ? rowDelim : delim.ToString();
            c.DataType = RW.DataType.DT_WSTR;
            c.MaximumWidth = 255;
            c.TextQualified = true;
            ((RW.IDTSName100)c).Name = cols[i];
        }
        // portable path: <DataFolder variable> + relative path
        cm.SetExpression("ConnectionString", "@[User::DataFolder] + \"" + relPath.Replace("\\", "\\\\") + "\"");
        return cm;
    }

    static string[] SplitHeader(string h, char d)
    {
        var parts = h.Split(d);
        for (int i = 0; i < parts.Length; i++) parts[i] = parts[i].Trim().Trim('"');
        return parts;
    }

    static string DetectRowDelimiter(string file)
    {
        using (var fs = File.OpenRead(file))
        {
            int b, prev = -1;
            while ((b = fs.ReadByte()) != -1) { if (b == '\n') return prev == '\r' ? "\r\n" : "\n"; prev = b; }
        }
        return "\r\n";
    }

    static TaskHost SqlTask(IDTSSequence container, string name, ConnectionManager cm, string sql)
    {
        var th = (TaskHost)container.Executables.Add("STOCK:SQLTask");
        th.Name = SafeName(name);
        th.Properties["Connection"].SetValue(th, cm.ID);
        th.Properties["SqlStatementSource"].SetValue(th, sql);
        return th;
    }

    static MainPipe DataFlow(IDTSSequence container, string name, out TaskHost th)
    {
        th = (TaskHost)container.Executables.Add("STOCK:PipelineTask");
        th.Name = SafeName(name);
        return (MainPipe)th.InnerObject;
    }

    static void Chain(IDTSSequence container, params Executable[] steps)
    {
        for (int i = 1; i < steps.Length; i++) container.PrecedenceConstraints.Add(steps[i - 1], steps[i]);
    }

    static void Save(Package p, string file)
    {
        var events = new Events();
        var res = p.Validate(null, null, events, null);
        Console.WriteLine("  validate " + p.Name + ": " + res + (events.Errors.Length > 0 ? "\n" + events.Errors : ""));
        new Application().SaveToXml(Path.Combine(OutDir, file), p, null);
        Console.WriteLine("  saved " + file);
    }

    // SSIS object names may not contain . [ ] / \ : = ? and similar characters
    static string SafeName(string n)
    {
        n = n.Replace("[", "").Replace("]", "").Replace(".", " ").Replace("/", "-").Replace("\\", "-").Replace(":", "-").Replace("=", "-").Replace("?", "");
        return Regex.Replace(n, " {2,}", " ").Trim();
    }

    // ------------------------------------------------------------------ pipeline helpers
    static IDTSComponentMetaData100 Comp(MainPipe mp, string classId, string name, out CManagedComponentWrapper w)
    {
        var c = mp.ComponentMetaDataCollection.New();
        c.ComponentClassID = classId;
        w = c.Instantiate();
        w.ProvideComponentProperties();
        c.Name = SafeName(name);
        return c;
    }

    static void Connect(MainPipe mp, IDTSOutput100 from, IDTSComponentMetaData100 to)
    {
        mp.PathCollection.New().AttachPathAndPropagateNotifications(from, to.InputCollection[0]);
    }

    static void UseConnection(IDTSComponentMetaData100 c, ConnectionManager cm)
    {
        c.RuntimeConnectionCollection[0].ConnectionManager = DtsConvert.GetExtendedInterface(cm);
        c.RuntimeConnectionCollection[0].ConnectionManagerID = cm.ID;
    }

    static IDTSOutput100 Out(IDTSComponentMetaData100 c, string name)
    {
        foreach (IDTSOutput100 o in c.OutputCollection) if (o.Name == name) return o;
        throw new Exception("Output not found: " + name + " on " + c.Name);
    }

    static IDTSOutput100 FirstNonErrorOut(IDTSComponentMetaData100 c)
    {
        foreach (IDTSOutput100 o in c.OutputCollection) if (!o.IsErrorOut) return o;
        throw new Exception("No output on " + c.Name);
    }

    static Dictionary<string, int> UseAllColumns(IDTSComponentMetaData100 c, CManagedComponentWrapper w)
    {
        var map = new Dictionary<string, int>();
        var input = c.InputCollection[0];
        var vin = input.GetVirtualInput();
        foreach (IDTSVirtualInputColumn100 vc in vin.VirtualInputColumnCollection)
        {
            w.SetUsageType(input.ID, vin, vc.LineageID, DTSUsageType.UT_READONLY);
            map[vc.Name] = vc.LineageID;
        }
        return map;
    }

    // [ColumnName] -> #lineageID (outside string literals)
    static string ToLineage(string expr, Dictionary<string, int> map)
    {
        var sb = new StringBuilder(); bool inStr = false;
        for (int i = 0; i < expr.Length; i++)
        {
            char ch = expr[i];
            if (ch == '"' && (i == 0 || expr[i - 1] != '\\')) { inStr = !inStr; sb.Append(ch); continue; }
            if (!inStr && ch == '[')
            {
                int j = expr.IndexOf(']', i);
                string name = expr.Substring(i + 1, j - i - 1);
                if (!map.ContainsKey(name)) throw new Exception("Unknown column in expression: " + name);
                sb.Append("#" + map[name]); i = j; continue;
            }
            sb.Append(ch);
        }
        return sb.ToString();
    }

    static IDTSComponentMetaData100 FlatSource(MainPipe mp, ConnectionManager cm, string name)
    {
        CManagedComponentWrapper w;
        var c = Comp(mp, CompFF, name, out w);
        UseConnection(c, cm);
        w.AcquireConnections(null); w.ReinitializeMetaData(); w.ReleaseConnections();
        return c;
    }

    static IDTSComponentMetaData100 Derived(MainPipe mp, IDTSOutput100 from, string name, Col[] cols)
    {
        CManagedComponentWrapper w;
        var c = Comp(mp, CompDC, name, out w);
        Connect(mp, from, c);
        var map = UseAllColumns(c, w);
        var output = c.OutputCollection[0];
        foreach (var col in cols)
        {
            var oc = output.OutputColumnCollection.New();
            oc.Name = col.Name;
            oc.SetDataTypeProperties(col.Type, col.Len, col.Prec, col.Scale, 0);
            oc.ExternalMetadataColumnID = 0;
            oc.ErrorRowDisposition = DTSRowDisposition.RD_FailComponent;
            oc.TruncationRowDisposition = DTSRowDisposition.RD_FailComponent;
            string friendly = col.Cast() + "(" + col.Expr + ")";
            var pe = oc.CustomPropertyCollection.New();
            pe.Name = "Expression"; pe.Value = ToLineage(friendly, map); pe.ContainsID = true;
            var pf = oc.CustomPropertyCollection.New();
            pf.Name = "FriendlyExpression"; pf.Value = friendly; pf.ContainsID = false;
        }
        return c;
    }

    // Returns the component; outputs are named after each condition's key, plus the default output
    static IDTSComponentMetaData100 Split(MainPipe mp, IDTSOutput100 from, string name, string[] outNames, string[] conditions)
    {
        CManagedComponentWrapper w;
        var c = Comp(mp, CompCS, name, out w);
        Connect(mp, from, c);
        var map = UseAllColumns(c, w);
        var def = c.OutputCollection[0];
        for (int i = 0; i < outNames.Length; i++)
        {
            var o = w.InsertOutput(DTSInsertPlacement.IP_BEFORE, def.ID);
            o.Name = outNames[i];
            w.SetOutputProperty(o.ID, "EvaluationOrder", i);
            w.SetOutputProperty(o.ID, "FriendlyExpression", conditions[i]);
            w.SetOutputProperty(o.ID, "Expression", ToLineage(conditions[i], map));
        }
        return c;
    }

    static IDTSComponentMetaData100 SortDedup(MainPipe mp, IDTSOutput100 from, string name, string[] keys, ICollection<string> passThrough)
    {
        CManagedComponentWrapper w;
        var c = Comp(mp, CompSort, name, out w);
        Connect(mp, from, c);
        w.SetComponentProperty("EliminateDuplicates", true);
        var input = c.InputCollection[0];
        var vin = input.GetVirtualInput();
        foreach (IDTSVirtualInputColumn100 vc in vin.VirtualInputColumnCollection)
        {
            int k = Array.IndexOf(keys, vc.Name);
            if (k < 0 && !passThrough.Contains(vc.Name)) continue;
            var ic = w.SetUsageType(input.ID, vin, vc.LineageID, DTSUsageType.UT_READONLY);
            if (k >= 0) w.SetInputColumnProperty(input.ID, ic.ID, "NewSortKeyPosition", k + 1);
        }
        return c;
    }

    static IDTSComponentMetaData100 Multicast(MainPipe mp, IDTSOutput100 from, string name, int outputs)
    {
        CManagedComponentWrapper w;
        var c = Comp(mp, CompMC, name, out w);
        Connect(mp, from, c);
        for (int i = 1; i < outputs; i++)
        {
            var o = w.InsertOutput(DTSInsertPlacement.IP_AFTER, c.OutputCollection[i - 1].ID);
            o.Name = "Multicast Output " + (i + 1);
        }
        return c;
    }

    // mapping: "sourceColumn=destColumn"
    static IDTSComponentMetaData100 Destination(MainPipe mp, IDTSOutput100 from, ConnectionManager cm, string table, string[] mapping)
    {
        return Destination(mp, from, cm, table, mapping, "OLE DB " + table);
    }

    static IDTSComponentMetaData100 Destination(MainPipe mp, IDTSOutput100 from, ConnectionManager cm, string table, string[] mapping, string name)
    {
        CManagedComponentWrapper w;
        var c = Comp(mp, CompDest, name, out w);
        UseConnection(c, cm);
        w.SetComponentProperty("AccessMode", 3);                 // table or view - fast load
        w.SetComponentProperty("OpenRowset", table);
        w.SetComponentProperty("FastLoadOptions", "TABLOCK,CHECK_CONSTRAINTS");
        Connect(mp, from, c);
        w.AcquireConnections(null); w.ReinitializeMetaData(); w.ReleaseConnections();
        var input = c.InputCollection[0];
        var vin = input.GetVirtualInput();
        foreach (var m in mapping)
        {
            var parts = m.Split('='); string srcName = parts[0], dstName = parts.Length > 1 ? parts[1] : parts[0];
            IDTSVirtualInputColumn100 vc = null;
            foreach (IDTSVirtualInputColumn100 v in vin.VirtualInputColumnCollection) if (v.Name == srcName) { vc = v; break; }
            if (vc == null) throw new Exception("Source column " + srcName + " not found for " + table);
            IDTSExternalMetadataColumn100 ext = null;
            foreach (IDTSExternalMetadataColumn100 e in input.ExternalMetadataColumnCollection) if (string.Equals(e.Name, dstName, StringComparison.OrdinalIgnoreCase)) { ext = e; break; }
            if (ext == null) throw new Exception("Destination column " + dstName + " not found in " + table);
            var ic = w.SetUsageType(input.ID, vin, vc.LineageID, DTSUsageType.UT_READONLY);
            w.MapInputColumn(input.ID, ic.ID, ext.ID);
        }
        return c;
    }

    static void RejectBranch(MainPipe mp, IDTSOutput100 from, ConnectionManager cm, string sourceFile, string reason, string rawIdColumn, string tag)
    {
        var dc = Derived(mp, from, "DC Reject info - " + tag, new[] {
            new Col("SourceFile", "W60", "\"" + sourceFile + "\""),
            new Col("RejectReason", "W200", "\"" + reason + "\""),
            new Col("RejectStudentID", "W20", "SUBSTRING(TRIM([" + rawIdColumn + "]),1,20)"),
            new Col("RawValue", "W400", "SUBSTRING([" + rawIdColumn + "],1,400)") });
        Destination(mp, dc.OutputCollection[0], cm, "[etl].[RejectedRows]",
            new[] { "SourceFile", "RejectReason", "RejectStudentID=StudentID", "RawValue" }, "OLE DB etl RejectedRows - " + tag);
    }

    // Generic operational data flow:
    // Source -> DC Clean -> Multicast -> [quality-log branches] + [optional Lookup] -> CS Validate -> Sort -> Destination
    static void OperationalFlow(MainPipe mp, ConnectionManager ff, ConnectionManager db, string sourceFile, string idColumn,
                                Col[] cols, Rule[] logRules, string invalidCondition, string invalidReason,
                                string[] sortKeys, string table, string[] mapping, bool courseLookup)
    {
        var src = FlatSource(mp, ff, "FF " + sourceFile);
        var dc = Derived(mp, FirstNonErrorOut(src), "DC Clean & standardize", cols);
        IDTSOutput100 main = dc.OutputCollection[0];

        if (logRules.Length > 0)
        {
            var mc = Multicast(mp, main, "Multicast - data quality log", logRules.Length + 1);
            main = mc.OutputCollection[0];
            for (int i = 0; i < logRules.Length; i++)
            {
                var cs = Split(mp, mc.OutputCollection[i + 1], "CS Detect - " + logRules[i].Reason,
                               new[] { "Issue" }, new[] { logRules[i].Condition });
                RejectBranch(mp, Out(cs, "Issue"), db, sourceFile, logRules[i].Reason, idColumn, "log " + (i + 1));
            }
        }

        if (courseLookup)
        {
            CManagedComponentWrapper w;
            var lk = Comp(mp, CompLkp, "LKP Course code exists", out w);
            UseConnection(lk, db);
            w.SetComponentProperty("SqlCommand", "SELECT CourseCode FROM stg.RefCourse");
            w.SetComponentProperty("NoMatchBehavior", 1);          // redirect rows to no match output
            Connect(mp, main, lk);
            w.AcquireConnections(null); w.ReinitializeMetaData(); w.ReleaseConnections();
            var input = lk.InputCollection[0]; var vin = input.GetVirtualInput();
            foreach (IDTSVirtualInputColumn100 vc in vin.VirtualInputColumnCollection)
                if (vc.Name == "CourseCode_c")
                {
                    var ic = w.SetUsageType(input.ID, vin, vc.LineageID, DTSUsageType.UT_READONLY);
                    w.SetInputColumnProperty(input.ID, ic.ID, "JoinToReferenceColumn", "CourseCode");
                }
            RejectBranch(mp, Out(lk, "Lookup No Match Output"), db, sourceFile, "Unknown course code", idColumn, "lookup");
            main = Out(lk, "Lookup Match Output");
        }

        var split = Split(mp, main, "CS Validate", new[] { "Invalid" }, new[] { invalidCondition });
        RejectBranch(mp, Out(split, "Invalid"), db, sourceFile, invalidReason, idColumn, "invalid");

        var pass = new List<string>();
        foreach (var m in mapping) pass.Add(m.Split('=')[0]);
        var sort = SortDedup(mp, Out(split, "Conditional Split Default Output"), "Sort - remove duplicates", sortKeys, pass);
        Destination(mp, sort.OutputCollection[0], db, table, mapping);
    }

    static void ReferenceFlow(MainPipe mp, ConnectionManager ff, ConnectionManager db, string file, Col[] cols, string table, string[] mapping)
    {
        var src = FlatSource(mp, ff, "FF " + file);
        var dc = Derived(mp, FirstNonErrorOut(src), "DC Convert types", cols);
        Destination(mp, dc.OutputCollection[0], db, table, mapping);
    }

    // ------------------------------------------------------------------ expressions
    static string CleanId(string c) { return "UPPER(REPLACE(TRIM([" + c + "]),\"-\",\"\"))"; }
    static string Int(string c) { return "(DT_I4)TRIM([" + c + "])"; }
    static string Bool01(string c) { return "TRIM([" + c + "])==\"1\""; }
    static string BoolText(string c)
    {
        string u = "UPPER(TRIM([" + c + "]))";
        return "(" + u + "==\"YES\" || " + u + "==\"Y\" || " + u + "==\"1\" || " + u + "==\"TRUE\") ? TRUE : ((" +
               u + "==\"NO\" || " + u + "==\"N\" || " + u + "==\"0\" || " + u + "==\"FALSE\") ? FALSE : NULL(DT_BOOL))";
    }
    static string Num(string c, int p, int s) { return "(DT_NUMERIC," + p + "," + s + ")REPLACE(TRIM([" + c + "]),\",\",\".\")"; }
    static string Map(string c, int len, params string[] pairs)   // pairs: "SOURCE1|SOURCE2=>Target"
    {
        string u = "UPPER(TRIM([" + c + "]))";
        string e = "NULL(DT_WSTR," + len + ")";
        for (int i = pairs.Length - 1; i >= 0; i--)
        {
            var p = pairs[i].Split(new[] { "=>" }, StringSplitOptions.None);
            var conds = new List<string>();
            foreach (var s in p[0].Split('|')) conds.Add(u + "==\"" + s + "\"");
            e = "(" + string.Join(" || ", conds.ToArray()) + ") ? (DT_WSTR," + len + ")\"" + p[1] + "\" : (" + e + ")";
        }
        return e;
    }
    const string BadId = "ISNULL([StudentID_c]) || LEN([StudentID_c]) != 8 || SUBSTRING([StudentID_c],1,3) != \"STU\"";

    // ------------------------------------------------------------------ package 1
    static void BuildEtl()
    {
        Console.WriteLine("Building EduGuard_ETL.dtsx");
        var p = NewPackage("EduGuard_ETL", "EduGuard: extract 10 raw files, clean them, load staging and build the star schema.");
        var db = OleDb(p);

        var truncate = SqlTask(p, "SQL - Truncate staging", db,
            "TRUNCATE TABLE stg.Student; TRUNCATE TABLE stg.Admission; TRUNCATE TABLE stg.AcademicRecord;\n" +
            "TRUNCATE TABLE stg.Finance; TRUNCATE TABLE stg.Outcome; TRUNCATE TABLE stg.RefCourse;\n" +
            "TRUNCATE TABLE stg.RefApplicationMode; TRUNCATE TABLE stg.RefPrevQualification;\n" +
            "TRUNCATE TABLE stg.RefParentQualification; TRUNCATE TABLE stg.RefNationality; TRUNCATE TABLE etl.RejectedRows;");

        // ---- Sequence 1: reference data
        var seqRef = (Sequence)p.Executables.Add("STOCK:SEQUENCE");
        seqRef.Name = "SEQ 1 - Load reference data";
        TaskHost th;
        ReferenceFlow(DataFlow(seqRef, "DFT Ref Courses", out th), FlatFile(p, "FF_RefCourses", "raw\\ref_courses.csv", ','), db, "ref_courses.csv",
            new[] { new Col("CourseCode", "I4", Int("course_code")), new Col("CourseName", "W60", "TRIM([course_name])"), new Col("School", "W40", "TRIM([school])") },
            "[stg].[RefCourse]", new[] { "CourseCode", "CourseName", "School" });
        ReferenceFlow(DataFlow(seqRef, "DFT Ref Application Modes", out th), FlatFile(p, "FF_RefAppModes", "raw\\ref_application_modes.csv", ','), db, "ref_application_modes.csv",
            new[] { new Col("ModeCode", "I4", Int("mode_code")), new Col("ModeName", "W80", "TRIM([mode_name])"), new Col("ModeGroup", "W30", "TRIM([mode_group])") },
            "[stg].[RefApplicationMode]", new[] { "ModeCode", "ModeName", "ModeGroup" });
        ReferenceFlow(DataFlow(seqRef, "DFT Ref Previous Qualifications", out th), FlatFile(p, "FF_RefPrevQual", "raw\\ref_previous_qualifications.csv", ','), db, "ref_previous_qualifications.csv",
            new[] { new Col("QualCode", "I4", Int("qualification_code")), new Col("QualName", "W80", "TRIM([qualification_name])"), new Col("EducationLevel", "W20", "TRIM([education_level])") },
            "[stg].[RefPrevQualification]", new[] { "QualCode", "QualName", "EducationLevel" });
        ReferenceFlow(DataFlow(seqRef, "DFT Ref Parent Qualifications", out th), FlatFile(p, "FF_RefParentQual", "raw\\ref_parent_qualifications.csv", ','), db, "ref_parent_qualifications.csv",
            new[] { new Col("QualCode", "I4", Int("qualification_code")), new Col("QualName", "W80", "TRIM([qualification_name])"), new Col("EducationLevel", "W20", "TRIM([education_level])") },
            "[stg].[RefParentQualification]", new[] { "QualCode", "QualName", "EducationLevel" });
        ReferenceFlow(DataFlow(seqRef, "DFT Ref Nationalities", out th), FlatFile(p, "FF_RefNationalities", "raw\\ref_nationalities.csv", ','), db, "ref_nationalities.csv",
            new[] { new Col("NationalityCode", "I4", Int("nationality_code")), new Col("Nationality", "W30", "TRIM([nationality])"), new Col("Region", "W30", "TRIM([region])") },
            "[stg].[RefNationality]", new[] { "NationalityCode", "Nationality", "Region" });

        // ---- Sequence 2: operational data
        var seqOps = (Sequence)p.Executables.Add("STOCK:SEQUENCE");
        seqOps.Name = "SEQ 2 - Extract, clean & stage operational data";

        // Students
        string ageT = "TRIM(REPLACE(LOWER([age_at_enrollment]),\"yrs\",\"\"))";
        string ageS = "(DT_I4)(LEN(" + ageT + ")==0 ? \"-1\" : " + ageT + ")";
        OperationalFlow(DataFlow(seqOps, "DFT Students (registry)", out th), FlatFile(p, "FF_StudentsRegistry", "raw\\students_registry.csv", ','), db,
            "students_registry.csv", "student_id",
            new[] {
                new Col("StudentID_c", "W10", CleanId("student_id")),
                new Col("Gender_c", "W10", Map("gender", 10, "M|MALE=>Male", "F|FEMALE=>Female")),
                new Col("Marital_c", "W30", Map("marital_status", 30, "SINGLE=>Single", "MARRIED=>Married", "WIDOWER=>Widower", "DIVORCED=>Divorced",
                                                "FACTO UNION|DE FACTO UNION=>De facto union", "LEGALLY SEPARATED=>Legally separated")),
                new Col("Age_c", "I4", "(" + ageS + " < 15 || " + ageS + " > 80) ? NULL(DT_I4) : " + ageS),
                new Col("NationalityCode_c", "I4", Int("nationality_code")),
                new Col("MotherQual_c", "I4", Int("mother_qualification_code")),
                new Col("FatherQual_c", "I4", Int("father_qualification_code")),
                new Col("Displaced_c", "BOOL", Bool01("displaced")),
                new Col("SpecialNeeds_c", "BOOL", Bool01("special_needs")),
                new Col("International_c", "BOOL", Bool01("international")) },
            new[] {
                new Rule("LEN(" + ageT + ") > 0 && ISNULL([Age_c])", "Invalid age - set to NULL"),
                new Rule("LEN(" + ageT + ") == 0", "Age missing - kept as NULL"),
                new Rule("ISNULL([Gender_c])", "Gender missing - set to Unknown") },
            BadId, "Invalid StudentID", new[] { "StudentID_c" }, "[stg].[Student]",
            new[] { "StudentID_c=StudentID", "Gender_c=Gender", "Marital_c=MaritalStatus", "NationalityCode_c=NationalityCode", "Age_c=AgeAtEnrollment",
                    "Displaced_c=IsDisplaced", "SpecialNeeds_c=HasSpecialNeeds", "International_c=IsInternational",
                    "MotherQual_c=MotherQualCode", "FatherQual_c=FatherQualCode" }, false);

        // Admissions (semicolon, decimal comma)
        string g = "REPLACE(TRIM([AdmissionGrade]),\",\",\".\")";
        string gN = "(DT_NUMERIC,6,1)(LEN(" + g + ")==0 ? \"0\" : " + g + ")";
        OperationalFlow(DataFlow(seqOps, "DFT Admissions", out th), FlatFile(p, "FF_Admissions", "raw\\admissions_export.csv", ';'), db,
            "admissions_export.csv", "StudentID",
            new[] {
                new Col("StudentID_c", "W10", CleanId("StudentID")),
                new Col("AppMode_c", "I4", Int("ApplicationMode")),
                new Col("AppOrder_c", "I4", Int("ApplicationOrder")),
                new Col("CourseCode_c", "I4", Int("CourseCode")),
                new Col("Attendance_c", "W10", "LEFT(UPPER(TRIM([Attendance])),1)==\"D\" ? (DT_WSTR,10)\"Daytime\" : (LEFT(UPPER(TRIM([Attendance])),1)==\"E\" ? (DT_WSTR,10)\"Evening\" : NULL(DT_WSTR,10))"),
                new Col("PrevQualCode_c", "I4", Int("PrevQualificationCode")),
                new Col("PrevQualGrade_c", "N5,1", Num("PrevQualificationGrade", 6, 1)),
                new Col("AdmissionGrade_c", "N5,1", "LEN(" + g + ")==0 ? NULL(DT_NUMERIC,6,1) : (" + gN + " > 200 ? ((" + gN + "/10 >= 95 && " + gN + "/10 <= 200) ? (DT_NUMERIC,6,1)(" + gN + "/10) : NULL(DT_NUMERIC,6,1)) : " + gN + ")"),
                new Col("Unemployment_c", "N4,1", Num("UnemploymentRate", 4, 1)),
                new Col("Inflation_c", "N4,1", Num("InflationRate", 4, 1)),
                new Col("GDP_c", "N5,2", Num("GDP", 5, 2)) },
            new[] {
                new Rule("LEN(" + g + ") == 0", "Admission grade missing - kept as NULL"),
                new Rule("LEN(" + g + ") > 0 && " + gN + " > 200", "Admission grade above 200 - rescaled by 1/10") },
            "ISNULL([StudentID_c]) || LEN([StudentID_c]) != 8 || ISNULL([Attendance_c])", "Invalid StudentID or attendance",
            new[] { "StudentID_c" }, "[stg].[Admission]",
            new[] { "StudentID_c=StudentID", "AppMode_c=ApplicationModeCode", "AppOrder_c=ApplicationOrder", "CourseCode_c=CourseCode",
                    "Attendance_c=AttendanceType", "PrevQualCode_c=PrevQualCode", "PrevQualGrade_c=PrevQualGrade", "AdmissionGrade_c=AdmissionGrade",
                    "Unemployment_c=UnemploymentRate", "Inflation_c=InflationRate", "GDP_c=GDP" }, true);

        // Academic records (long format)
        string gr = "TRIM([avg_grade])";
        string grMissing = "(" + gr + "==\"\" || UPPER(" + gr + ")==\"N/A\")";
        OperationalFlow(DataFlow(seqOps, "DFT Academic Records", out th), FlatFile(p, "FF_AcademicRecords", "raw\\academic_records.csv", ','), db,
            "academic_records.csv", "student_id",
            new[] {
                new Col("StudentID_c", "W10", CleanId("student_id")),
                new Col("SemesterNo_c", "UI1", "FINDSTRING([semester],\"1\",1) > 0 ? (DT_UI1)1 : (FINDSTRING([semester],\"2\",1) > 0 ? (DT_UI1)2 : NULL(DT_UI1))"),
                new Col("UnitsCredited_c", "I4", Int("units_credited")),
                new Col("UnitsEnrolled_c", "I4", Int("units_enrolled")),
                new Col("UnitsEvaluated_c", "I4", Int("units_evaluated")),
                new Col("UnitsApproved_c", "I4", Int("units_approved")),
                new Col("AvgGrade_c", "N5,2", grMissing + " ? NULL(DT_NUMERIC,5,2) : (DT_NUMERIC,5,2)(" + grMissing + " ? \"0\" : " + gr + ")"),
                new Col("UnitsWithoutEval_c", "I4", Int("units_without_eval")) },
            new[] { new Rule(grMissing, "Grade blank or N/A - kept as NULL") },
            "ISNULL([StudentID_c]) || LEN([StudentID_c]) != 8 || ISNULL([SemesterNo_c]) || (!ISNULL([AvgGrade_c]) && ([AvgGrade_c] < 0 || [AvgGrade_c] > 20))",
            "Invalid StudentID, semester or grade", new[] { "StudentID_c", "SemesterNo_c" }, "[stg].[AcademicRecord]",
            new[] { "StudentID_c=StudentID", "SemesterNo_c=SemesterNo", "UnitsCredited_c=UnitsCredited", "UnitsEnrolled_c=UnitsEnrolled",
                    "UnitsEvaluated_c=UnitsEvaluated", "UnitsApproved_c=UnitsApproved", "AvgGrade_c=AvgGrade", "UnitsWithoutEval_c=UnitsWithoutEval" }, false);

        // Finance
        OperationalFlow(DataFlow(seqOps, "DFT Finance", out th), FlatFile(p, "FF_Finance", "raw\\finance_status.csv", ','), db,
            "finance_status.csv", "student_id",
            new[] {
                new Col("StudentID_c", "W10", CleanId("student_id")),
                new Col("IsDebtor_c", "BOOL", BoolText("debtor")),
                new Col("TuitionUpToDate_c", "BOOL", BoolText("tuition_fees_up_to_date")),
                new Col("IsScholarship_c", "BOOL", BoolText("scholarship_holder")) },
            new Rule[0], BadId, "Invalid StudentID", new[] { "StudentID_c" }, "[stg].[Finance]",
            new[] { "StudentID_c=StudentID", "IsDebtor_c=IsDebtor", "TuitionUpToDate_c=TuitionUpToDate", "IsScholarship_c=IsScholarship" }, false);

        // Outcomes
        string st = "UPPER(TRIM([final_status]))";
        OperationalFlow(DataFlow(seqOps, "DFT Outcomes", out th), FlatFile(p, "FF_Outcomes", "raw\\student_outcomes.csv", ','), db,
            "student_outcomes.csv", "student_id",
            new[] {
                new Col("StudentID_c", "W10", CleanId("student_id")),
                new Col("Status_c", "W10", "FINDSTRING(" + st + ",\"DROP\",1) > 0 ? (DT_WSTR,10)\"Dropout\" : (FINDSTRING(" + st + ",\"GRAD\",1) > 0 ? (DT_WSTR,10)\"Graduate\" : (FINDSTRING(" + st + ",\"ENROL\",1) > 0 ? (DT_WSTR,10)\"Enrolled\" : NULL(DT_WSTR,10)))") },
            new Rule[0], BadId + " || ISNULL([Status_c])", "Invalid StudentID or status", new[] { "StudentID_c" }, "[stg].[Outcome]",
            new[] { "StudentID_c=StudentID", "Status_c=FinalStatus" }, false);

        var dims = SqlTask(p, "SQL - Load dimensions (dw.usp_LoadDimensions)", db, "EXEC dw.usp_LoadDimensions;");
        var facts = SqlTask(p, "SQL - Load facts (dw.usp_LoadFacts)", db, "EXEC dw.usp_LoadFacts;");
        var log = SqlTask(p, "SQL - Log completion", db,
            "INSERT etl.LoadLog (PackageName, StepName, RowsAffected) SELECT 'EduGuard_ETL', 'Package finished', COUNT(*) FROM dw.FactEnrollment;");
        Chain(p, truncate, seqRef, seqOps, dims, facts, log);
        Save(p, "EduGuard_ETL.dtsx");
    }

    // ------------------------------------------------------------------ package 2
    static void BuildPredictions()
    {
        Console.WriteLine("Building EduGuard_LoadPredictions.dtsx");
        var p = NewPackage("EduGuard_LoadPredictions", "EduGuard: load the ML notebook's dropout predictions into dw.FactDropoutRisk.");
        var db = OleDb(p);
        var truncate = SqlTask(p, "SQL - Truncate stg.DropoutPrediction", db, "TRUNCATE TABLE stg.DropoutPrediction;");
        TaskHost dft;
        var mp = DataFlow(p, "DFT Load predictions", out dft);
        var ff = FlatFile(p, "FF_Predictions", "ml_output\\dropout_predictions.csv", ',');
        var src = FlatSource(mp, ff, "FF dropout_predictions.csv");
        var dc = Derived(mp, FirstNonErrorOut(src), "DC Convert types", new[] {
            new Col("StudentID_c", "W10", "TRIM([StudentID])"),
            new Col("DataSplit_c", "W10", "TRIM([DataSplit])"),
            new Col("ActualOutcome_c", "W10", "TRIM([ActualOutcome])"),
            new Col("Probability_c", "N6,4", "(DT_NUMERIC,6,4)TRIM([DropoutProbability])"),
            new Col("PredictedLabel_c", "W10", "TRIM([PredictedLabel])"),
            new Col("RiskBand_c", "W10", "TRIM([RiskBand])"),
            new Col("ModelName_c", "W40", "TRIM([ModelName])") });
        Destination(mp, dc.OutputCollection[0], db, "[stg].[DropoutPrediction]",
            new[] { "StudentID_c=StudentID", "DataSplit_c=DataSplit", "ActualOutcome_c=ActualOutcome", "Probability_c=DropoutProbability",
                    "PredictedLabel_c=PredictedLabel", "RiskBand_c=RiskBand", "ModelName_c=ModelName" });
        var load = SqlTask(p, "SQL - Load dw.FactDropoutRisk (dw.usp_LoadPredictions)", db, "EXEC dw.usp_LoadPredictions;");
        Chain(p, truncate, dft, load);
        Save(p, "EduGuard_LoadPredictions.dtsx");
    }
}

class Events : DefaultEvents
{
    public string Errors = "";
    public override bool OnError(DtsObject source, int errorCode, string subComponent, string description, string helpFile, int helpContext, string idofInterfaceWithError)
    {
        Errors += "    ERROR [" + subComponent + "] " + description + "\n";
        return false;
    }
}
