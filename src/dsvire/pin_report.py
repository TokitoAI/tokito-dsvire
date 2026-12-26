"""Offline pin inspection sheet. Only escaped text and local raster crops enter HTML."""

from __future__ import annotations

from html import escape
from typing import Any

_SOURCES = {
    "table": "Pin table",
    "pinout": "Pinout drawing",
    "package": "Package drawing",
    "text": "Prose",
}
_TITLES = {
    "agree": "The pin readings agree",
    "contradiction": "The pin readings disagree",
    "not_sure": "Not sure about these pins",
}
_STYLE = """
:root{color-scheme:light dark;--paper:#e7ebe4;--ink:#1c1914;--muted:#5d584f;--rule:#bbb9ae;--panel:#f4f1ea;--accent:#903e16}
@media(prefers-color-scheme:dark){
:root{--paper:#171b19;--ink:#f4f1ea;--muted:#c3c2b8;--rule:#525850;--panel:#242823;--accent:#ffa474}}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.5 "IBM Plex Sans",Segoe UI,sans-serif;overflow-wrap:anywhere}
main{max-width:990px;margin:auto;padding:26px clamp(16px,4vw,46px) 64px}
nav,header,.pair,.source,footer{display:flex;justify-content:space-between;gap:12px;align-items:baseline}
nav,footer,.source,.label,small{font:500 .81rem/1.5 "IBM Plex Mono",Consolas,monospace}
nav{border-bottom:1px solid var(--ink);padding-bottom:12px;align-items:center;flex-wrap:wrap}
nav strong{font-size:1rem;letter-spacing:-.04em}
nav strong:before{content:"";display:inline-block;width:10px;height:12px;vertical-align:-1px;border:2px solid var(--ink);box-shadow:inset 0 0 0 2px var(--paper);background:var(--accent);margin-right:9px}
header{display:block;margin:36px 0 30px}
h1,h2,p,blockquote{margin:0}
h1{font-size:clamp(2rem,4.8vw,3.15rem);letter-spacing:-.046em;line-height:1.09;font-weight:600}
header p{margin-top:12px;font-size:1.1rem}
small,footer,.source span,section p{color:var(--muted)}
small{display:block;margin-top:12px}
article{border-top:2px solid var(--accent);margin-bottom:26px;background:var(--panel);break-inside:avoid}
article.uncertain{border-top:1px dashed var(--muted)}
.label{color:var(--accent);text-transform:uppercase;letter-spacing:.08em}
h2{font-size:1.27rem;line-height:1.3;letter-spacing:-.018em;padding:14px 20px;display:flex;align-items:center;justify-content:space-between;gap:10px}
.pair{align-items:stretch;gap:0;border-top:1px solid var(--rule)}
section{padding:18px 20px 22px;flex:1;min-width:0}
section+section{border-left:1px solid var(--rule)}
.source{flex-wrap:wrap;gap:4px}
bdi{display:block;font:600 1.65rem/1.2 "IBM Plex Mono",Consolas,monospace;margin:12px 0}
blockquote{font-size:.97rem}
img{display:block;max-width:100%;height:auto;margin-top:16px;border:1px solid var(--rule)}
aside{border-top:1px solid var(--rule);padding:16px 0}
aside p+p{margin-top:6px}
.note{padding:12px 20px;border-top:1px solid var(--rule);color:var(--muted)}
details{margin-top:20px;border-block:1px solid var(--rule)}
summary{cursor:pointer;font-weight:600;padding:14px 0}
:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
dl{margin:0 0 14px;display:grid;grid-template-columns:minmax(92px,1fr) 3fr;gap:10px}
dd{margin:0;color:var(--muted)}
footer{margin-top:24px;flex-wrap:wrap}
@media(max-width:580px){
main{padding-top:16px}header{margin:26px 0}.pair{display:block}
section+section{border:0;border-top:1px solid var(--rule)}
section,h2{padding:14px}h2{font-size:1.1rem}.label{font-size:.73rem}
}
@media print{
:root{color-scheme:light;--paper:white;--panel:white;--ink:black;--accent:black;--muted:#333;--rule:#999}
main{padding:0}body{font-size:11pt}header{margin:18px 0}h1{font-size:24pt}
.pair{display:flex}section+section{border:0;border-left:1px solid var(--rule)}
summary{display:none}details::details-content{content-visibility:visible}
}
"""


def render_side(
    citation: dict[str, Any], crops: dict[str, str], label: str = "", place: str = ""
) -> str:
    """One cited reading. ``label`` and ``place`` replace the source name and page."""
    label = escape(label) or _SOURCES[citation["source"]]
    page = f"Page {int(citation['page'])}" if citation.get("page") else "Page unavailable"
    page = escape(place) or page
    value = citation.get("name") or f"{citation['pin_count']} pins"
    quote = citation.get("quote")
    evidence = f"<blockquote>“{escape(quote)}”</blockquote>" if quote else ""
    crop = crops.get(citation.get("crop", ""))
    if crop:
        evidence += f'<img src="data:image/png;base64,{escape(crop)}" alt="Crop from {label.lower()}, {page.lower()}">'
    return (
        f'<section><div class="source"><strong>{label}</strong><span>{page}</span></div>'
        f"<bdi>{escape(value)}</bdi>{evidence}</section>"
    )


def _finding(item: dict[str, Any], crops: dict[str, str]) -> str:
    heading = "Pin " + escape(item["number"]) if item["number"] else "Pin count"
    conflict = item["verdict"] == "contradiction"
    label = "Conflict" if conflict else "Unclear"
    if item["kind"] == "pin_missing":
        heading += " missing from " + _SOURCES[item["citations"][1]["source"]].lower()
    sides = "".join(render_side(c, crops) for c in item["citations"])
    return (
        f'<article class="{"conflict" if conflict else "uncertain"}"><h2>{heading}'
        f'<span class="label">{label}</span></h2><div class="pair">{sides}</div></article>'
    )


def _coverage(readings: dict[str, Any]) -> str:
    rows = []
    for key, label in _SOURCES.items():
        reading = readings[key]
        description = "No usable reading"
        if reading["pin_count"]:
            description = f"{reading['pin_count']} pins stated"
        elif n := reading["claims"]:
            description = f"{n} assignment{'s' if n != 1 else ''}"
            if key in ("table", "pinout"):
                description += " · " + ("complete" if reading["complete"] else "partial")
        if reading["reason"]:
            description += " · " + escape(reading["reason"])
        rows.append(f"<dt>{label}</dt><dd>{description}</dd>")
    return "".join(rows)


def render_page(title: str, part: str, tag: str, body: str, footer: str) -> str:
    """Wrap already escaped markup in the shared offline sheet."""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · {part}</title><style>{_STYLE}</style></head>
<body><main><nav><strong>DS-ViRe</strong><span>{tag}</span></nav>
<header><h1>{title}</h1><p>{part}</p></header>
{body}
{footer}
</main></body></html>"""


def render_part(identity: dict[str, str]) -> str:
    return " · ".join(escape(identity[k]) for k in ("manufacturer", "mpn", "package"))


def render_report(report: dict[str, Any]) -> str:
    title = _TITLES[report["verdict"]]
    items = sorted(report["findings"], key=lambda f: f["verdict"] != "contradiction")
    findings = "".join(_finding(f, report["crops_png_base64"]) for f in items if f["citations"])
    notes = "".join(f"<p>{escape(f['detail'])}</p>" for f in items if not f["citations"])
    if notes:
        notes = f"<aside>{notes}</aside>"
    if not items:
        notes = "<aside>The table and pinout agree on every numbered pin. This checks consistency only.</aside>"
    digest = escape(report["content_sha256"])
    return render_page(
        title,
        render_part(report["identity"]),
        "PIN CHECK",
        f"{findings}{notes}\n<details open><summary>What was read</summary>"
        f"<dl>{_coverage(report['readings'])}</dl></details>",
        f"<footer><span>PDF · SHA-256</span><span>{digest}</span></footer>",
    )
