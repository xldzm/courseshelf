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
  margin: 17mm 19mm 17mm 19mm;
  @bottom-center { content: counter(page); font-size: 9pt; color: #555; }
}
* { box-sizing: border-box; }
body { margin: 0; padding: 0; font-family: "Times New Roman", "Liberation Serif", "Noto Serif", serif; font-size: 10.4pt; line-height: 1.34; color: #252525; text-align: justify; text-align-last: left; }
.report { max-width: 172mm; margin: 0 auto; }
h1, h2, h3, h4 { color: #111; line-height: 1.22; page-break-after: avoid; }
h1 { font-size: 17pt; margin: 0 0 10px; text-align: center; font-weight: bold; }
h2 { font-size: 13pt; margin: 10px 0 5px; padding-bottom: 3px; border-bottom: 1px solid #555; text-align: left; }
h3 { font-size: 10.6pt; margin: 6px 0 2px; text-align: left; }
h4 { font-size: 10pt; margin: 8px 0 3px; text-align: left; }
p { margin: 0 0 4px; orphans: 2; widows: 2; }
blockquote { margin: 6px 0 8px; padding: 5px 8px; border-left: .8px solid #555; background: #f7f7f7; color: #252525; }
blockquote p { margin: 0; }
ul, ol { margin: 4px 0 8px; padding-left: 19px; }
li { margin: 1.5px 0; }
table { width: 100%; margin: 7px auto 8px; border-collapse: collapse; font-size: 8.2pt; line-height: 1.3; }
thead { display: table-header-group; border-top: 1.2px solid #333; border-bottom: .7px solid #333; }
tbody { border-bottom: 1.2px solid #333; }
tr { page-break-inside: avoid; }
th, td { border: 0; border-bottom: .35px solid #999; padding: 4px 5px; vertical-align: top; }
th { background: #f1f1f1; color: #111; text-align: left; font-weight: bold; }
code { font-family: "Cascadia Mono", Consolas, monospace; font-size: 8pt; color: #111; overflow-wrap: anywhere; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; background: #f7f7f7; border: .5px solid #777; padding: 7px; font: 7.7pt/1.32 "Cascadia Mono", Consolas, monospace; page-break-inside: avoid; }
pre code { font-size: inherit; }
a { color: #111; text-decoration: none; overflow-wrap: anywhere; }
img { display: block; width: 100%; max-height: 225mm; object-fit: contain; margin: 6px auto 7px; page-break-inside: avoid; }
p:has(> img) { text-align: center; }
hr { border: 0; border-top: .8px solid #333; margin: 12px 0; }
.report > h1:first-child { margin-top: 0; padding: 0; border: 0; font-size: 17pt; }
.report > h2:nth-child(2) { margin: 0 0 10px; padding: 0; border: 0; font-size: 12pt; text-align: center; }
.report > h2:nth-child(2) + p { margin: 0 0 6px; font-size: 9.4pt; text-align: center; }
.report > h2:nth-child(2) ~ blockquote { margin-top: 8px; }
.report > h2[id="4-technical-design"], .report > h3[id="representative-search-sql"], .report > h2[id="5-database-and-system-evaluation"], .report > h2[id="7-current-limitations"], .report > h2[id="8-references"], .report > h2[id="appendix-a-reproducibility-and-run-evidence"] { page-break-before: always; }
.report > h2 { margin-top: 10px; }
.report > h2[id="4-technical-design"], .report > h3[id="representative-search-sql"], .report > h2[id="5-database-and-system-evaluation"], .report > h2[id="7-current-limitations"], .report > h2[id="8-references"], .report > h2[id="appendix-a-reproducibility-and-run-evidence"] { margin-top: 0; }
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
