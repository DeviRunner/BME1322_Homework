"""Build the self-contained HTML and portable directory ZIP using only Python's stdlib."""
import argparse
import html
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
READ = lambda name: (ROOT / name).read_text(encoding="utf-8")
SCRIPTS = re.compile(r'<script defer src="([a-z0-9.-]+)"></script>')
STYLES = re.compile(r'<link rel="stylesheet" href="([a-z0-9.-]+)">')


def embed(script_path, attributes=""):
    raw = READ(script_path)
    if re.search(r"</script|<!--", raw, re.I):
        raise ValueError(f"Unsafe inline script content in {script_path}")
    return f"<script{attributes}>\n{raw}\n</script>\n"


def build_html(output):
    original = READ("index.html")
    scripts = SCRIPTS.findall(original)
    assert scripts[-1] == "app.js" and "planner.js" in scripts and "atlas-data.js" in scripts
    body = SCRIPTS.sub("", original)
    body = STYLES.sub(lambda match: "<style>\n" + READ(match[1]) + "\n</style>", body)
    license_copy = html.escape(READ("voice/LICENSE.txt"))
    body = re.sub(r'<a href="voice/LICENSE\.txt"[^>]*>Apache 2\.0 许可</a>。</p>',
                  lambda _: "Apache 2.0 许可。</p><details><summary>查看许可全文</summary>"
                  '<pre style="white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px">'
                  + license_copy + "</pre></details>", body)
    before, after = body.split("</body>")
    assert "voice/LICENSE.txt" not in before and "defer src=" not in before
    pending = output.with_suffix(".building")
    with pending.open("w", encoding="utf-8", newline="\n") as out:
        out.write(before)
        for name in ("mandarin-0.js", "mandarin-1.js", "vosk.js"):
            attr = f' type="application/octet-stream" id="offline-{name}"'
            out.write(embed("voice/" + name, attr))
        # Initialize after all offline voice resources and the DOM exist.
        for name in scripts:
            out.write(embed(name))
        out.write("</body>" + after)
    pending.replace(output)
    print(output.name, output.stat().st_size, "bytes")


def build_zip(output):
    pending = output.with_suffix(".building")
    allow = {".css", ".html", ".js", ".txt", ".md", ".cjs", ".py"}
    items = [f for f in ROOT.rglob("*") if f.is_file() and f.suffix in allow
             and not any(p.startswith(".") for p in f.relative_to(ROOT).parts)]
    with zipfile.ZipFile(pending, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in sorted(items):
            z.write(f, "Atlas-MRI/" + f.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(pending) as z:
        if z.testzip() is not None or "Atlas-MRI/index.html" not in z.namelist():
            raise ValueError("Invalid archive")
    pending.replace(output)
    print(output.name, output.stat().st_size, "bytes", len(items), "files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--html-only", action="store_true")
    args = parser.parse_args()
    build_html(ROOT.parent / "atlas-slice-planning.html")
    if not args.html_only:
        build_zip(ROOT.parent / "Atlas-MRI-offline.zip")

