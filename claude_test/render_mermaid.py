# Purpose: issue #23, Mermaid labels clipped in the README. Renders every
# ```mermaid block of the given Markdown files with mermaid 11 in headless
# Chromium (GitHub dark colours), saves a PNG per diagram and reports
# labels that do not fit: an HTML label (foreignObject) whose text is
# larger than its box is clipped; an SVG text label that runs past its
# node or subgraph outline. Two passes: mermaid's own font, then a wider
# font swapped in after layout (a viewer whose font differs from the one
# mermaid measured with, as in the VS Code preview).
# Run: <venv with playwright>/bin/python claude_test/render_mermaid.py
#      OUT_DIR FILE.md [FILE.md ...]
import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

chrome = str(
    Path.home() / ".cache/ms-playwright/chromium-1255/chrome-linux64/chrome"
)
out_dir = Path(sys.argv[1])
out_dir.mkdir(parents=True, exist_ok=True)
blocks = []
for md in sys.argv[2:]:
    text = Path(md).read_text()
    for i, m in enumerate(re.finditer(r"```mermaid\n(.*?)```", text, re.S)):
        line = text[: m.start()].count("\n") + 1
        blocks.append((f"{Path(md).parent.name or 'root'}_{line}", m.group(1)))

mermaid_js = "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js"
# GitHub's dark theme background and UI font stack.
page_html = f"""<!doctype html><html><head><meta charset=utf-8>
<script src="{mermaid_js}"></script>
<style>body{{background:#0d1117;color:#e6edf3;margin:16px;
font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",
Helvetica,Arial,sans-serif}}</style>
</head><body><div id=d></div></body></html>"""
render_js = """async c => {
  mermaid.initialize({startOnLoad: false, theme: 'dark'});
  try {
    const r = await mermaid.render('g' + Date.now(), c);
    document.getElementById('d').innerHTML = r.svg;
    return null;
  } catch (e) { return String(e); }
}"""

check_js = """() => {
  const bad = [];
  const margin = 2;
  const inside = (inner, outer) =>
    inner.x >= outer.x - margin && inner.y >= outer.y - margin &&
    inner.x + inner.width <= outer.x + outer.width + margin &&
    inner.y + inner.height <= outer.y + outer.height + margin;
  const svgLabel = (label, shape) => {
    if (!label || !shape || label.querySelector('foreignObject')) return;
    // Both boxes in the same (parent) coordinates.
    const lb = label.getBoundingClientRect();
    const sb = shape.getBoundingClientRect();
    if (!inside(lb, sb))
      bad.push({text: label.textContent.trim(),
                box: [Math.round(sb.width), Math.round(sb.height)],
                need: [Math.round(lb.width), Math.round(lb.height)]});
  };
  document.querySelectorAll('g.node').forEach(n => svgLabel(
    n.querySelector('g.label'),
    n.querySelector(':scope > rect, :scope > polygon, :scope > path,'
                    + ' :scope > circle, :scope > g > path')));
  document.querySelectorAll('g.cluster').forEach(c => svgLabel(
    c.querySelector('g.cluster-label'), c.querySelector(':scope > rect')));
  document.querySelectorAll('foreignObject').forEach(fo => {
    const w = parseFloat(fo.getAttribute('width'));
    const div = fo.querySelector('div');
    if (!div) return;
    const sw = div.scrollWidth, sh = div.scrollHeight;
    const h = parseFloat(fo.getAttribute('height'));
    if (sw > w + 1 || sh > h + 1)
      bad.push({text: div.innerText.replace(/\\n/g, ' / '),
                box: [Math.round(w), Math.round(h)],
                need: [sw, sh]});
  });
  return bad;
}"""

report = {}
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=chrome)
    page = browser.new_page(viewport={"width": 1100, "height": 900})
    for name, code in blocks:
        page.set_content(page_html)
        error = page.evaluate(render_js, code)
        if error:
            report[name] = {"error": error}
            continue
        page.wait_for_timeout(300)
        own = page.evaluate(check_js)
        page.locator("#d svg").screenshot(path=str(out_dir / f"{name}.png"))
        # Swap the label font after layout to a wider face.
        page.add_style_tag(
            content="foreignObject div, foreignObject span, foreignObject p,"
            " svg text, svg tspan"
            "{font-family:'DejaVu Sans',Verdana,sans-serif !important}"
        )
        page.wait_for_timeout(100)
        swapped = page.evaluate(check_js)
        page.locator("#d svg").screenshot(
            path=str(out_dir / f"{name}_widefont.png")
        )
        report[name] = {"clipped": own, "clipped_with_wider_font": swapped}
    browser.close()
print(json.dumps(report, indent=1, ensure_ascii=False))
