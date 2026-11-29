"""Printable case file (one self-contained HTML page). Every value comes from the investigation result;
all filing text and names are HTML-escaped and no script is included."""

from html import escape

STYLE = """
body{font:14px/1.5 Georgia,'Times New Roman',serif;color:#111;max-width:860px;margin:24px auto;padding:0 16px}
h1{font-size:22px;margin:0 0 4px} h2{font-size:16px;margin:24px 0 8px;border-bottom:1px solid #999;padding-bottom:3px}
table{border-collapse:collapse;width:100%;font-size:12.5px} th,td{border:1px solid #bbb;padding:4px 6px;text-align:left;vertical-align:top}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.notice{border:2px solid #111;padding:8px 12px;margin:12px 0;font-weight:bold} .small{font-size:12px;color:#444}
.passage{border-left:3px solid #666;padding:4px 10px;margin:8px 0;white-space:pre-wrap;overflow-wrap:anywhere}
mark{background:#ffe58a} .keep{break-inside:avoid}
@media print{body{margin:0;max-width:none} mark{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""


def _num(v, digits: int = 3, sign: bool = False) -> str:
    if v is None:
        return "&ndash;"
    return f"{v:+.{digits}f}" if sign else f"{v:.{digits}f}"


def _value(v) -> str:
    return "&ndash;" if v is None else f"{v:.4g}"


def _table(head: list[tuple[str, bool]], rows: list[list[str]]) -> str:
    cls = ['class="n"' if numeric else "" for _, numeric in head]
    top = "".join(f"<th {c}>{h}</th>" for (h, _), c in zip(head, cls, strict=True))
    body = "".join("<tr>" + "".join(f"<td {c}>{v}</td>" for v, c in zip(r, cls, strict=True)) + "</tr>" for r in rows)
    return f"<table><thead><tr>{top}</tr></thead><tbody>{body}</tbody></table>"


def _passage(p: dict) -> str:
    text, out, last = p["text"], [], 0
    for a, b in p["highlights"]:
        out.append(escape(text[last:a]) + "<mark>" + escape(text[a:b]) + "</mark>")
        last = b
    out.append(escape(text[last:]))
    terms = ", ".join(f"&ldquo;{escape(t['term'])}&rdquo; {_num(t['contribution'], 4, True)}" for t in p["terms"])
    return (f'<div class="keep"><p><strong>Passage {p["index"]}</strong> &middot; characters {p["start"]:,}&ndash;{p["end"]:,} &middot; '
            f'attributed {_num(p["contribution"], 4, True)} (with generic terms {_num(p["contribution_with_generic_terms"], 4, True)})</p>'
            f'<div class="passage">{"".join(out)}</div><p class="small">Largest terms here: {terms}</p></div>')


def render(report: dict, n_factors: int = 10) -> str:
    r, inv = report["result"], report["investigation"]
    src, groups, text, peer = inv["source"], inv["reasons"], inv["passages"], inv["peers"]
    ids = [["Company", escape(src["company"])], ["Source of inputs", escape(src["description"])],
           ["Fiscal year", str(src["fiscal_year"] or "unknown")]]
    if src.get("filing"):
        f = src["filing"]
        ids += [["SEC CIK", str(f["cik"])], ["Filing file", escape(f["filename"])], ["Section", escape(f["section"])]]
    ids += [["Text length", f"{src['text_characters']:,} characters"], ["Text SHA-256", src["text_sha256"]],
            ["Model", f"{escape(r['model_version'])}, artifact SHA-256 {escape(inv['artifact_sha256'] or 'not recorded')}"],
            ["Generated (UTC)", inv["generated_at"]]]
    scores = [[name, _num(r[f"{k}_score"], 3), _num(r[f"{k}_percentile"], 1)]
              for name, k in (("Financial", "financial"), ("MD&amp;A text", "nlp"), ("Fusion", "fusion"))]
    reasons = [[escape(g["group"]), _num(g["contribution"], 3, True), f"{100 * g['share_of_movement']:.0f}%"] for g in groups["groups"]]
    reasons += [["Intercept (starting point)", _num(groups["intercept"], 3, True), ""],
                ["<strong>Fusion score</strong>", f"<strong>{_num(groups['fusion_score'], 3, True)}</strong>", ""]]
    factors = [[escape(f["label"]), _value(f["value"]), _num(f["contribution"], 3, True),
                "estimated (training median)" if f["estimated"] else ("clipped to training range" if f["clipped"] else "")]
               for f in inv["factors"][:n_factors]]
    if peer["available"]:
        rows = [[escape(f["label"]), _value(f["value"]), _value(f["peer_median"]), _num(f["percentile"], 0),
                 str(f["peers_with_value"]), str(f["peers_missing"])] for f in peer["features"]]
        peers = (f"<p>{peer['peers']} peers. {escape(peer['definition'])}</p>"
                 + _table([("Measure", False), ("Company", True), ("Peer median", True), ("Percentile", True),
                           ("With value", True), ("Missing", True)], rows))
    else:
        peers = f"<p>No peer comparison: {escape(peer['reason'])}</p><p class='small'>{escape(peer['definition'])}</p>"
    raising = "".join(_passage(p) for p in text["raising"]) or "<p>No passage raised the text score through non-generic terms.</p>"
    lowering = "".join(_passage(p) for p in text["lowering"]) or "<p>No passage lowered the text score through non-generic terms.</p>"
    items = lambda xs: "<ul>" + "".join(f"<li>{escape(x)}</li>" for x in xs) + "</ul>"  # noqa: E731
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>VERITAS case file: {escape(src['company'])}</title><style>{STYLE}</style></head><body>
<h1>VERITAS case file: {escape(src['company'])}</h1>
<div class="notice">Research prototype. This is a statistical screening result, not a finding or accusation of fraud.</div>
{_table([("Item", False), ("Value", False)], ids)}
<h2>1. Result: {escape(r['risk_level'])} risk rank</h2>
<p>The level is the rank of the fusion score against training-period firm-years. Scores are logits, not probabilities.</p>
{_table([("Model", False), ("Score", True), ("Percentile", True)], scores)}
<h2>2. What moved the fusion score</h2>
{_table([("Part", False), ("Contribution", True), ("Share of movement", True)], reasons)}
<p class="small">{escape(groups['note'])}</p>
<h2>3. Largest financial factors (model explanation)</h2>
{_table([("Measure", False), ("Value", True), ("Contribution", True), ("Data note", False)], factors)}
<h2>4. Peer comparison</h2>{peers}
<h2>5. Passages whose wording raised the text score</h2>
<p class="small">{escape(text['method'])} {escape(text['generic_rule'])} Highlighted passage text is quoted verbatim from the input.</p>
<p>Text score {_num(text['text_score'], 4, True)} = intercept {_num(text['text_score_intercept'], 4, True)} + all terms {_num(text['term_total'], 4, True)}.
Of the term total, {_num(text['located_in_passages'], 4, True)} is located in {text['passages_total']} passages and
{_num(text['not_located'], 4, True)} (phrases spanning two passages) is not. Generic terms account for {_num(text['generic_total'], 4, True)}.</p>
{raising}
<h2>6. Passages whose wording lowered the text score</h2>{lowering}
<h2>7. Input notes</h2>{items(r['warnings']) if r['warnings'] else '<p>None.</p>'}
<h2>8. Limitations</h2>{items(r['limitations'])}
</body></html>"""
