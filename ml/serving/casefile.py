"""Printable case file and investigation report (one self-contained HTML page). Every value comes from the
investigation result or the saved case; all filing text, names and notes are HTML-escaped and no script is
included."""

from html import escape

RISK_STATEMENT = "Risk signals identify filings worth reviewing. They do not establish fraud, wrongdoing, or intent."
SOURCES = {
    "real": ["Financial items and ratios: the research dataset of Bao et al. (Compustat-based firm-years).",
             "Filing text: Item 7 (MD&A) from the EDGAR-CORPUS dataset.",
             "Training labels: SEC Accounting and Auditing Enforcement Releases, as distributed with the research data."],
    "fictional": ["All figures and text are synthetic and written for demonstration; they describe no real company.",
                  "Training labels: SEC Accounting and Auditing Enforcement Releases, as distributed with the research data."],
    "user": ["Figures and text were entered or edited by the user and have not been checked against any filing.",
             "Training labels: SEC Accounting and Auditing Enforcement Releases, as distributed with the research data."],
}
STATUS_NAMES = {"open": "Open", "in_review": "In review", "closed": "Closed"}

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


def _items(values: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{escape(v)}</li>" for v in values) + "</ul>"


def _quoted(item: dict) -> str:
    p = item.get("passage")
    if p is None:
        attributed = "Not one of the model&rsquo;s passage divisions, so no contribution is attributed to it."
    else:
        attributed = (f"Passage {p['index']}: attributed {_num(p['contribution'], 4, True)} to the text score "
                      f"(with generic terms {_num(p['contribution_with_generic_terms'], 4, True)}).")
    note = (f"<p><strong>Investigator&rsquo;s note:</strong></p><div class=\"passage\">{escape(item['note'])}</div>"
            if item["note"] else "")
    return (f'<div class="keep"><p><strong>Characters {item["start"]:,}&ndash;{item["end"]:,}</strong> &middot; added '
            f'{escape(item["created_at"])}</p><div class="passage">{escape(item["quote"])}</div>'
            f'<p class="small">{attributed} Text SHA-256 {escape(item["text_sha256"])}.</p>{note}</div>')


def _case_sections(case: dict, result: dict) -> tuple[str, list[tuple[str, str]], list[tuple[str, str]]]:
    """The case table, the sections that precede the limitations, and those that follow them."""
    saved = case["snapshot"]
    table = _table([("Case", False), ("Value", False)], [
        ["Number", str(case["id"])], ["Title", escape(case["title"])], ["Status", STATUS_NAMES[case["status"]]],
        ["Created (UTC)", escape(case["created_at"])], ["Last changed (UTC)", escape(case["updated_at"])],
        ["Result when saved", f"{escape(saved['risk_level'])} risk rank, fusion percentile {_num(saved['fusion_percentile'], 1)}, "
                              f"score {_num(saved['fusion_score'], 3)}"],
        ["Result in this report", f"{escape(result['risk_level'])} risk rank, fusion percentile {_num(result['fusion_percentile'], 1)}, "
                                  f"score {_num(result['fusion_score'], 3)}"],
    ])
    if case["model_changed"]:
        table += ('<div class="notice">The model has changed since this case was saved. The figures below come from the current '
                  "model and may differ from the saved result.</div>")
    quoted = "".join(_quoted(e) for e in case["evidence"]) or "<p>No passage has been added to this case.</p>"
    notes = (f'<div class="passage">{escape(case["notes"])}</div>' if case["notes"] else "<p>No notes.</p>")
    before = [
        ("Passages selected by the investigator",
         "<p class=\"small\">Chosen by a person, quoted verbatim from the analysed text. Selection is not a finding.</p>" + quoted),
        ("Investigator&rsquo;s notes",
         "<p class=\"small\">The investigator&rsquo;s own statements. VERITAS has not verified them.</p>" + notes),
    ]
    timeline = _table([("Time (UTC)", False), ("Event", False)], [[escape(e["at"]), escape(e["detail"])] for e in case["events"]])
    after = [
        ("Method", "<ol>" + "".join(f"<li><strong>{escape(s['step'])}.</strong> {escape(s['detail'])}</li>" for s in case["pipeline"]) + "</ol>"),
        ("Data sources", _items(SOURCES[case["source_kind"]])),
        ("Timeline", timeline),
    ]
    return table, before, after


def render(report: dict, n_factors: int = 10, case: dict | None = None) -> str:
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
    case_table, before, after = _case_sections(case, r) if case else ("", [], [])
    sections = [
        (f"Result: {escape(r['risk_level'])} risk rank",
         "<p>The level is the rank of the fusion score against training-period firm-years. Scores are logits, not probabilities.</p>"
         + _table([("Model", False), ("Score", True), ("Percentile", True)], scores)),
        ("What moved the fusion score",
         _table([("Part", False), ("Contribution", True), ("Share of movement", True)], reasons)
         + f'<p class="small">{escape(groups["note"])}</p>'),
        ("Largest financial factors (model explanation)",
         _table([("Measure", False), ("Value", True), ("Contribution", True), ("Data note", False)], factors)),
        ("Peer comparison", peers),
        ("Passages whose wording raised the text score",
         f'<p class="small">{escape(text["method"])} {escape(text["generic_rule"])} Highlighted passage text is quoted verbatim from the input.</p>'
         f"<p>Text score {_num(text['text_score'], 4, True)} = intercept {_num(text['text_score_intercept'], 4, True)} + all terms {_num(text['term_total'], 4, True)}. "
         f"Of the term total, {_num(text['located_in_passages'], 4, True)} is located in {text['passages_total']} passages and "
         f"{_num(text['not_located'], 4, True)} (phrases spanning two passages) is not. Generic terms account for {_num(text['generic_total'], 4, True)}.</p>"
         + raising),
        ("Passages whose wording lowered the text score", lowering),
        *before,
        ("Input notes", _items(r["warnings"]) if r["warnings"] else "<p>None.</p>"),
        ("Limitations", _items(r["limitations"])),
        *after,
    ]
    body = "".join(f"<h2>{n}. {heading}</h2>{content}" for n, (heading, content) in enumerate(sections, 1))
    kind = "investigation report" if case else "case file"
    heading = f"VERITAS {kind}: {escape(case['title'] if case else src['company'])}"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{heading}</title><style>{STYLE}</style></head><body>
<h1>{heading}</h1>
<div class="notice">Research prototype. This is a statistical screening result, not a finding or accusation of fraud.<br>{RISK_STATEMENT}</div>
{case_table}
{_table([("Item", False), ("Value", False)], ids)}
{body}
</body></html>"""
