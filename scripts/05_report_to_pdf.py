"""Converts docs/Project_Report.md to docs/EduGuard_Project_Report.pdf (markdown -> HTML -> headless Edge)."""
import os, subprocess, markdown
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
docs = os.path.join(root, "docs")
import re
src = open(os.path.join(docs, "Project_Report.md"), encoding="utf-8").read()
# Python-Markdown needs a blank line before a list that follows a paragraph line
src = re.sub(r"(?m)^(?![-*] |\d+\. |\s|$|\|)(.+)\n(?=(?:[-*] |\d+\. ))", r"\1\n\n", src)
body = markdown.markdown(src,
                         extensions=["tables", "fenced_code"])
css = """
@page { size: A4; margin: 16mm 15mm; }
body { font-family: 'Segoe UI', Arial, sans-serif; font-size: 10.5pt; color: #1F2D3D; line-height: 1.45; }
h1 { color: #C0392B; font-size: 22pt; margin: 0 0 4px; } h3 { margin-top: 0; color: #4A5A6A; }
h2 { color: #2E86AB; border-bottom: 2px solid #2E86AB; padding-bottom: 3px; margin-top: 22px; page-break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 12px; font-size: 9pt; page-break-inside: avoid; }
th { background: #2E86AB; color: #fff; text-align: left; } th, td { border: 1px solid #ccd5dd; padding: 4px 6px; }
tr:nth-child(even) td { background: #f4f7f9; }
img { max-width: 100%; display: block; margin: 8px auto 14px; border: 1px solid #dde3e8; page-break-inside: avoid; }
pre { background: #f4f7f9; padding: 8px; font-size: 8.5pt; border-left: 3px solid #2E86AB; white-space: pre-wrap; }
code { font-family: Consolas, monospace; font-size: 9pt; } hr { border: 0; border-top: 1px solid #ccd5dd; }
"""
html_path = os.path.join(docs, "Project_Report.html")
open(html_path, "w", encoding="utf-8").write(
    f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>EduGuard Project Report</title><style>{css}</style></head><body>{body}</body></html>")
pdf = os.path.join(docs, "EduGuard_Project_Report.pdf")
edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
subprocess.run([edge, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                f"--print-to-pdf={pdf}", "file:///" + html_path.replace("\\", "/")], check=True, timeout=120)
print("wrote", pdf, os.path.getsize(pdf), "bytes")
