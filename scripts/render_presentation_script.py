"""Render the English CourseShelf narration script to a print-ready PDF."""

from pathlib import Path
import subprocess

import markdown

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "reports" / "5003-presentation-script.md"
HTML = ROOT / "reports" / "5003-presentation-script.html"
PDF = ROOT / "output" / "pdf" / "5003-video-script.pdf"
PRINTER = ROOT / "scripts" / "print_course_report.mjs"

STYLES = r"""
@page {
  size: A4;
  margin: 18mm 18mm 19mm;
  @top-left { content: "COURSESHELF / 5003"; color: #61727b; font-size: 8pt; }
  @top-right { content: "VIDEO NARRATION"; color: #61727b; font-size: 8pt; }
  @bottom-right { content: "PAGE " counter(page) " / " counter(pages); color: #61727b; font-size: 8pt; }
}
* { box-sizing: border-box; }
body { margin: 0; color: #20323a; font: 10pt/1.45 "Segoe UI", "Microsoft YaHei", Arial, sans-serif; }
main { max-width: 180mm; margin: 0 auto; }
h1, h2, h3 { color: #103b42; line-height: 1.22; page-break-after: avoid; }
h1 { font-size: 27pt; margin: 0 0 12pt; border-bottom: 3pt solid #14766d; padding-bottom: 8pt; }
h2 { font-size: 16pt; margin: 15pt 0 6pt; border-top: 1.5pt solid #99c0ba; padding-top: 6pt; }
h3 { font-size: 12pt; margin: 12pt 0 5pt; }
p { margin: 4pt 0 6pt; }
li { margin: 1pt 0; }
ul { padding-left: 19pt; }
strong { color: #14594f; }
code { font: 9pt Consolas, monospace; color: #195969; background: #edf4f5; padding: 1pt 2pt; }
blockquote { background: #eaf4f1; border-left: 3pt solid #14766d; margin: 7pt 0; padding: 6pt 9pt; break-inside: avoid; }
p:has(> strong:first-child) { background: #f1f6f5; border-left: 2pt solid #a4c8c1; margin: 5pt 0; padding: 4pt 7pt; color: #345b5a; }
hr { border: 0; border-top: 1pt solid #c8d5d4; margin: 12pt 0; }
"""

def main():
    body = markdown.markdown(
        SOURCE.read_text(encoding="utf-8"),
        extensions=["tables", "fenced_code", "sane_lists"],
        output_format="html5",
    )
    document = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>CourseShelf Video Narration Script</title>
  <style>{STYLES}</style>
</head>
<body><main>{body}</main></body>
</html>"""
    HTML.write_text(document, encoding="utf-8")
    PDF.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["node", str(PRINTER), str(HTML), str(PDF)], cwd=ROOT, check=True)
    print(f"Wrote {HTML}")
    print(f"Wrote {PDF}")

if __name__ == "__main__":
    main()
