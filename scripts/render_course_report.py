"""Convert the editable course-report Markdown into a print-ready HTML and PDF."""

import subprocess
import sys
from pathlib import Path

import markdown


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "reports" / "5003-report-draft.md"
HTML = ROOT / "reports" / "5003-report-draft.html"
PDF = ROOT / "output" / "pdf" / "XXXX-report.pdf"
PRINTER = ROOT / "scripts" / "print_course_report.mjs"

STYLES = r"""
@page {
  size: A4;
  margin: 19mm 18mm 19mm;
  @top-left { content: "DATABASE COURSE PROJECT"; color: #53657b; font-size: 8pt; }
  @top-right { content: "COURSESHELF REPORT"; color: #53657b; font-size: 8pt; }
  @bottom-right { content: "Page " counter(page); color: #53657b; font-size: 8pt; }
}
* { box-sizing: border-box; }
body { margin: 0; color: #182638; font: 9.5pt/1.48 "Segoe UI", "Microsoft YaHei", Arial, sans-serif; }
.report { max-width: 180mm; margin: 0 auto; }
h1, h2, h3, h4 { color: #102d49; line-height: 1.2; page-break-after: avoid; }
h1 { font-size: 25pt; letter-spacing: -.4pt; margin: 0 0 12pt; }
h2 { font-size: 16pt; margin: 22pt 0 8pt; padding-bottom: 4pt; border-bottom: 1px solid #c8d4df; }
h3 { font-size: 11.5pt; margin: 15pt 0 6pt; }
h4 { font-size: 10pt; margin: 12pt 0 4pt; }
p { margin: 5pt 0 8pt; orphans: 3; widows: 3; }
blockquote { margin: 9pt 0; padding: 7pt 10pt; border-left: 3pt solid #4976a2; background: #f1f5f8; color: #344960; }
blockquote p { margin: 0; }
ul, ol { margin: 4pt 0 9pt; padding-left: 20pt; }
li { margin: 2pt 0; }
table { width: 100%; border-collapse: collapse; margin: 8pt 0 12pt; font-size: 8pt; line-height: 1.34; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
th { background: #e9f0f5; color: #183754; text-align: left; }
th, td { border: .6pt solid #c8d4df; padding: 5pt 6pt; vertical-align: top; }
code { font-family: "Cascadia Code", Consolas, monospace; font-size: 8pt; color: #234a6d; overflow-wrap: anywhere; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; background: #f4f7f9; border: .6pt solid #d6e0e8; padding: 8pt; font: 7.4pt/1.36 "Cascadia Code", Consolas, monospace; break-inside: avoid; }
pre code { font-size: inherit; }
a { color: #1b5d91; text-decoration: none; overflow-wrap: anywhere; }
img { display: block; width: 100%; max-height: 238mm; object-fit: contain; margin: 8pt auto 12pt; break-inside: avoid; }
p:has(> img) { text-align: center; }
hr { border: 0; border-top: 1pt solid #c8d4df; margin: 18pt 0; }
.report > h1:first-child { margin-top: 36mm; padding-bottom: 10pt; border-bottom: 3pt solid #275c89; font-size: 31pt; }
.report > h2:nth-child(2) { margin-top: 18pt; border: 0; font-size: 20pt; }
.report > h2:nth-child(2) + p { color: #435d75; font-size: 11pt; }
.report > h2:nth-child(2) ~ p:nth-of-type(-n+4) { font-size: 9pt; }
.report > h2:nth-child(2) ~ blockquote { margin-top: 28pt; }
.report > h2[id="1-group-information"], .report > h2[id="4-technical-design"], .report > h2[id="5-database-and-system-evaluation"], .report > h2[id="7-current-limitations"], .report > h2[id="8-references"], .report > h2[id="appendix-a-reproducibility-and-run-evidence"] { break-before: page; }
.report > h2 { margin-top: 18pt; }
.report > h2[id="1-group-information"], .report > h2[id="4-technical-design"], .report > h2[id="5-database-and-system-evaluation"], .report > h2[id="7-current-limitations"], .report > h2[id="8-references"], .report > h2[id="appendix-a-reproducibility-and-run-evidence"] { margin-top: 0; }
"""


def main():
    source = SOURCE.read_text(encoding="utf-8")
    body = markdown.markdown(
        source,
        extensions=["tables", "fenced_code", "sane_lists", "toc"],
        output_format="html5",
    )
    document = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>CourseShelf - Database Course Project Report</title>
  <style>""" + STYLES + """</style>
</head>
<body><main class="report">""" + body + """</main></body>
</html>"""
    HTML.write_text(document, encoding="utf-8")
    PDF.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["node", str(PRINTER), str(HTML), str(PDF)],
        cwd=ROOT,
        check=True,
    )
    print(f"Wrote {HTML}")
    print(f"Wrote {PDF}")


if __name__ == "__main__":
    try:
        main()
    except ModuleNotFoundError as error:
        if error.name == "markdown":
            print("Install the report renderer with: .venv\\Scripts\\python.exe -m pip install -r reports\\requirements.txt", file=sys.stderr)
        raise
