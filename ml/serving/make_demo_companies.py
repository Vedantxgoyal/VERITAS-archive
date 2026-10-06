"""Generate ml/serving/demo_companies.json: twelve FICTIONAL, synthetic example companies.

Each has two years of fundamentals (US$ millions) and a template-composed MD&A. The profiles differ in
size, growth, leverage, receivables behaviour and the tone of the text, so the models produce a spread of
different readings. These are inputs only: nothing here is a prediction, no real company is described,
and no profile is labelled as fraudulent. Deterministic (no randomness).

    python make_demo_companies.py
"""

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "demo_companies.json"

# name, description, tags, financial profile, text themes
# profile keys: at0 total assets (prior year), g sales growth, at_g asset growth, s_at sales/assets (prior), gm gross margin now/prior,
#   nm net margin now/prior, dso receivable days now/prior, dio inventory days now/prior, lev liabilities/assets now/prior,
#   cash cash/assets, ppe gross PP&E/assets, std short-term debt/assets, ltd long-term debt/assets, act current assets/assets,
#   re retained earnings/assets, csho shares (m), px share price
PROFILES = [
    dict(id="steady-manufacturer", name="Harborline Industrial Components", tags=["manufacturing", "stable"],
         desc="Mid-sized parts maker with steady growth, moderate leverage and normal receivables.",
         at0=861, g=0.094, at_g=0.05, s_at=0.86, gm=(0.217, 0.220), nm=(0.049, 0.048), dso=(53, 51), dio=(55, 56), lev=(0.57, 0.58),
         cash=0.025, ppe=0.60, std=0.02, ltd=0.14, act=0.41, re=0.24, csho=24.6, px=23.4,
         themes=dict(sales="steady", margin="costs", recv="normal", inv="normal", liq="adequate", acct="none", legal="ordinary", outlook="moderate")),
    dict(id="fast-growth-software", name="Brightwave Licensing Systems", tags=["software", "rapid growth", "receivables"],
         desc="Fast-growing licence vendor whose receivables are growing much faster than sales.",
         at0=310, g=0.46, at_g=0.52, s_at=0.78, gm=(0.74, 0.77), nm=(0.12, 0.09), dso=(112, 78), dio=(0, 0), lev=(0.44, 0.38), cash=0.10, ppe=0.12,
         std=0.01, ltd=0.08, act=0.78, re=0.05, csho=41.0, px=38.5,
         themes=dict(sales="rapid", margin="mix", recv="extended", inv="none", liq="adequate", acct="estimates", legal="ordinary", outlook="confident")),
    dict(id="distressed-retailer", name="Copperfield Home Stores", tags=["retail", "leverage", "going concern"],
         desc="Highly leveraged retailer with falling sales, losses and going-concern language.",
         at0=640, g=-0.11, at_g=-0.06, s_at=1.55, gm=(0.236, 0.272), nm=(-0.041, -0.012), dso=(9, 8), dio=(118, 96), lev=(0.93, 0.79), cash=0.012, ppe=0.55,
         std=0.12, ltd=0.38, act=0.45, re=-0.06, csho=18.2, px=1.35,
         themes=dict(sales="decline", margin="pressure", recv="normal", inv="build", liq="going_concern", acct="impairment", legal="creditors", outlook="uncertain")),
    dict(id="biotech-cash-burn", name="Meridian Therapeutics", tags=["biotech", "pre-revenue", "cash burn"],
         desc="Clinical-stage company with minimal revenue, large losses and a short cash runway.",
         at0=185, g=0.30, at_g=-0.18, s_at=0.03, gm=(0.55, 0.60), nm=(-6.4, -5.1), dso=(60, 55), dio=(0, 0), lev=(0.31, 0.18), cash=0.62, ppe=0.10,
         std=0.0, ltd=0.20, act=0.80, re=-0.80, csho=52.0, px=7.9,
         themes=dict(sales="tiny", margin="rd", recv="normal", inv="none", liq="runway", acct="none", legal="ordinary", outlook="trials")),
    dict(id="regulated-utility", name="Lakeshore Electric & Gas", tags=["utility", "very large", "regulated"],
         desc="Large regulated utility: huge asset base, stable low-growth earnings, heavy long-term debt.",
         at0=18400, g=0.032, at_g=0.045, s_at=0.24, gm=(0.43, 0.44), nm=(0.085, 0.084), dso=(41, 40), dio=(22, 23), lev=(0.68, 0.67), cash=0.012, ppe=1.35,
         std=0.03, ltd=0.33, act=0.10, re=0.16, csho=212.0, px=47.2,
         themes=dict(sales="steady", margin="fuel", recv="normal", inv="normal", liq="strong", acct="none", legal="regulatory", outlook="moderate")),
    dict(id="commodity-chemicals", name="Ashgrove Specialty Chemicals", tags=["chemicals", "margin squeeze"],
         desc="Commodity chemicals producer squeezed between input costs and customer pricing.",
         at0=2250, g=0.021, at_g=0.03, s_at=0.71, gm=(0.148, 0.205), nm=(0.011, 0.047), dso=(58, 52), dio=(88, 74), lev=(0.62, 0.56), cash=0.03, ppe=0.95,
         std=0.04, ltd=0.26, act=0.36, re=0.31, csho=96.0, px=18.1,
         themes=dict(sales="flat", margin="pressure", recv="slower", inv="build", liq="adequate", acct="none", legal="environmental", outlook="uncertain")),
    dict(id="acquisitive-rollup", name="Granite Peak Services Group", tags=["services", "acquisitions", "asset growth"],
         desc="Serial acquirer: assets and debt jump after purchases funded by new borrowing.",
         at0=520, g=0.58, at_g=0.71, s_at=0.92, gm=(0.31, 0.33), nm=(0.052, 0.061), dso=(74, 63), dio=(18, 17), lev=(0.71, 0.55), cash=0.04, ppe=0.28,
         std=0.06, ltd=0.34, act=0.35, re=0.10, csho=33.5, px=29.8,
         themes=dict(sales="acquisition", margin="mix", recv="acquired", inv="normal", liq="stretched", acct="purchase", legal="ordinary", outlook="integration")),
    dict(id="restaurant-turnaround", name="Juniper Table Restaurants", tags=["restaurants", "turnaround", "small cap"],
         desc="Small restaurant chain recovering from losses with refinanced debt and new management.",
         at0=146, g=0.041, at_g=-0.02, s_at=1.28, gm=(0.64, 0.61), nm=(0.018, -0.026), dso=(5, 6), dio=(9, 10), lev=(0.74, 0.82), cash=0.035, ppe=0.95,
         std=0.05, ltd=0.30, act=0.14, re=-0.09, csho=11.4, px=6.2,
         themes=dict(sales="recovering", margin="recovery", recv="normal", inv="normal", liq="refinanced", acct="none", legal="ordinary", outlook="turnaround")),
    dict(id="declining-telecom-equipment", name="Vantage Signal Equipment", tags=["telecom", "declining", "inventory"],
         desc="Mature equipment maker with shrinking sales and rising inventory.",
         at0=1130, g=-0.17, at_g=-0.04, s_at=0.69, gm=(0.287, 0.345), nm=(0.006, 0.058), dso=(72, 61), dio=(131, 97), lev=(0.40, 0.37), cash=0.11, ppe=0.42,
         std=0.01, ltd=0.12, act=0.62, re=0.37, csho=64.0, px=9.7,
         themes=dict(sales="decline", margin="pressure", recv="slower", inv="build", liq="strong", acct="inventory", legal="patent", outlook="uncertain")),
    dict(id="aggressive-recognition", name="Sterling Ridge Technologies", tags=["technology", "revenue +45%", "receivables +90%"],
         desc="Stress-test pattern: very fast sales growth, receivables and inventory far outrunning sales, changed accounting estimates.",
         at0=420, g=0.45, at_g=0.62, s_at=0.95, gm=(0.402, 0.371), nm=(0.118, 0.071), dso=(131, 68), dio=(104, 62), lev=(0.61, 0.46), cash=0.03, ppe=0.30,
         std=0.07, ltd=0.20, act=0.66, re=0.08, csho=28.0, px=44.0,
         themes=dict(sales="rapid", margin="improving", recv="extended", inv="build", liq="stretched", acct="revenue_policy", legal="inquiry", outlook="confident")),
    dict(id="asset-heavy-shipping", name="Northern Star Marine Transport", tags=["shipping", "asset heavy", "cyclical"],
         desc="Cyclical shipping company with a heavy fleet, high debt and sharply varying earnings.",
         at0=3300, g=0.26, at_g=0.08, s_at=0.28, gm=(0.52, 0.31), nm=(0.19, 0.02), dso=(36, 44), dio=(14, 15), lev=(0.64, 0.69), cash=0.06, ppe=1.20,
         std=0.06, ltd=0.45, act=0.12, re=0.05, csho=148.0, px=11.8,
         themes=dict(sales="cyclical", margin="rates", recv="normal", inv="normal", liq="covenants", acct="none", legal="ordinary", outlook="cyclical")),
    dict(id="global-conglomerate", name="Atlas Meridian Holdings", tags=["very large", "conglomerate", "size effect"],
         desc="Very large diversified group: shows how firm size alone raises the financial score (the main signal found in the research).",
         at0=96000, g=0.05, at_g=0.07, s_at=0.52, gm=(0.30, 0.31), nm=(0.058, 0.061), dso=(61, 58), dio=(66, 63), lev=(0.74, 0.72), cash=0.05, ppe=0.62,
         std=0.05, ltd=0.30, act=0.38, re=0.22, csho=1250.0, px=42.0,
         themes=dict(sales="steady", margin="costs", recv="normal", inv="normal", liq="adequate", acct="none", legal="regulatory", outlook="moderate")),
    dict(id="high-serial-acquirer", name="Redwater Acquisition Holdings", tags=["high-risk band", "very large", "acquisitions", "restated"],
         desc="High-band illustration: very large serial acquirer with surging receivables, restated prior periods and an SEC information request.",
         at0=64000, g=0.52, at_g=0.66, s_at=0.58, gm=(0.27, 0.31), nm=(0.071, 0.064), dso=(96, 62), dio=(88, 63), lev=(0.83, 0.64), cash=0.03, ppe=0.40,
         std=0.07, ltd=0.38, act=0.30, re=0.07, csho=880.0, px=51.0,
         ratios=dict(dch_rec=0.20, dch_inv=0.14, soft_assets=0.85, ch_rsst=0.9, ch_cs=1.5),
         themes=dict(sales="acquisition", margin="mix", recv="acquired", inv="build", liq="stretched", acct="purchase", legal="inquiry", outlook="integration"),
         extra="Acquisitions. During the year the Company completed several business acquisitions with an aggregate purchase price of approximately $2.4 billion, financed "
               "through our revolving credit facility and the issuance of additional shares. The acquisitions contributed increased sales, but at a lower margin, and the "
               "expansion of our platforms required substantial investment. Diluted earnings per share and net income reflect an extraordinary charge related to the "
               "acquisitions. Restatement. In connection with a review by the SEC, the Company restated its financial statements for prior periods to correct the timing of "
               "revenue and certain derivative transactions. The restated results are incorporated herein by reference, and the Company has received a request from the SEC "
               "for additional information."),
    dict(id="high-receivables-surge", name="Crestline Global Services", tags=["high-risk band", "very large", "receivables surge", "revenue policy"],
         desc="High-band illustration: large services group whose receivables and accruals jumped after a change in revenue recognition.",
         at0=41000, g=0.38, at_g=0.44, s_at=0.66, gm=(0.38, 0.34), nm=(0.121, 0.070), dso=(121, 66), dio=(40, 31), lev=(0.79, 0.65), cash=0.025, ppe=0.22,
         std=0.06, ltd=0.30, act=0.52, re=0.09, csho=640.0, px=39.0,
         ratios=dict(dch_rec=0.24, dch_inv=0.10, soft_assets=0.90, ch_rsst=1.1, ch_cs=2.5),
         themes=dict(sales="rapid", margin="improving", recv="extended", inv="normal", liq="stretched", acct="revenue_policy", legal="inquiry", outlook="confident"),
         extra="Revenue Recognition. During the year management changed the timing of revenue recognition for certain long-term contracts and recorded increased sales and "
               "earnings per share as a result. Receivables increased by approximately $1.1 billion, and the Company extended its revolving credit and credit facility to fund "
               "working capital. Prior periods were restated for the change, and the results are incorporated herein by reference. The SEC has requested information about "
               "the contracts, and a class action has been filed on behalf of shareholders."),
    dict(id="high-healthcare-roll-up", name="Ironbridge Healthcare Systems", tags=["high-risk band", "large", "acquisitions", "class action"],
         desc="High-band illustration: mid-large healthcare roll-up with fast growth through acquisitions, higher leverage and shareholder litigation.",
         at0=19500, g=0.44, at_g=0.58, s_at=0.72, gm=(0.30, 0.34), nm=(0.066, 0.058), dso=(104, 72), dio=(34, 28), lev=(0.80, 0.62), cash=0.03, ppe=0.30,
         std=0.06, ltd=0.36, act=0.34, re=0.06, csho=410.0, px=36.0,
         ratios=dict(dch_rec=0.19, dch_inv=0.13, soft_assets=0.84, ch_rsst=0.85, ch_cs=1.2),
         themes=dict(sales="acquisition", margin="pressure", recv="acquired", inv="build", liq="stretched", acct="purchase", legal="inquiry", outlook="integration"),
         extra="Growth Through Acquisitions. The acquisitions completed during the year, including business acquisitions in three new markets, increased sales by approximately "
               "$3.2 billion. The expansion of our platforms and the integration of the acquisitions resulted in a lower margin. We funded the acquisitions through the "
               "revolving credit facility and the issuance of shares, and net interest expense increased. A class action has been filed against the Company; the Company "
               "has also been asked by the SEC to provide documents, and certain prior-period results may be restated."),
    dict(id="high-telecom-expansion", name="Tidewater Telecom Expansion", tags=["high-risk band", "very large", "expansion", "leverage"],
         desc="High-band illustration: very large telecom builder expanding networks on borrowed money, with accrual changes and restated results.",
         at0=82000, g=0.33, at_g=0.48, s_at=0.41, gm=(0.52, 0.55), nm=(0.052, 0.084), dso=(98, 66), dio=(52, 38), lev=(0.88, 0.74), cash=0.02, ppe=0.95,
         std=0.08, ltd=0.50, act=0.17, re=0.04, csho=1900.0, px=28.0,
         ratios=dict(dch_rec=0.30, dch_inv=0.22, soft_assets=0.95, ch_rsst=1.3, ch_cs=5.0),
         themes=dict(sales="rapid", margin="pressure", recv="extended", inv="build", liq="stretched", acct="revenue_policy", legal="inquiry", outlook="confident"),
         extra="Expansion. The expansion of our network platforms required capital expenditures of approximately $9 billion, financed under our revolving credit facility and "
               "the issuance of additional debt and shares. Net interest expense increased, and the Company is not in compliance with certain terms of its credit facility. "
               "Growth in increased sales and earnings per share was affected by the timing of certain transactions, which the Company restated; the restated results "
               "and derivative disclosures are incorporated herein by reference, and the SEC has requested additional information."),
    dict(id="high-mid-size-distributor", name="Foxhall Industrial Distribution", tags=["high-risk band", "mid-size", "receivables growth"],
         desc="High-band illustration: mid-size distributor (about $4 billion of assets); the elevated receivables and soft-asset ratios still reach High, a little below the largest firms.",
         at0=3200, g=0.31, at_g=0.40, s_at=0.95, gm=(0.22, 0.25), nm=(0.058, 0.044), dso=(94, 60), dio=(96, 66), lev=(0.76, 0.62), cash=0.03, ppe=0.25,
         std=0.08, ltd=0.26, act=0.62, re=0.08, csho=95.0, px=22.0,
         ratios=dict(dch_rec=0.18, dch_inv=0.12, soft_assets=0.80, ch_rsst=0.7, ch_cs=1.0),
         themes=dict(sales="rapid", margin="improving", recv="extended", inv="build", liq="stretched", acct="estimates", legal="ordinary", outlook="confident"),
         extra="Acquisitions and Credit Facility. We completed two business acquisitions during the year, which increased sales, and drew on our revolving credit facility to fund "
               "them. Receivables and inventories grew faster than sales."),
    dict(id="micro-cap-startup", name="Pinecone Wireless Micro", tags=["micro-cap", "very small", "thin disclosure"],
         desc="Very small company with tiny assets, thin margins and short, cautious disclosure.",
         at0=4.2, g=0.18, at_g=0.10, s_at=1.10, gm=(0.27, 0.29), nm=(-0.021, -0.006), dso=(64, 52), dio=(70, 61), lev=(0.69, 0.61), cash=0.05, ppe=0.30,
         std=0.15, ltd=0.20, act=0.62, re=-0.22, csho=6.8, px=1.9,
         themes=dict(sales="rapid", margin="pressure", recv="slower", inv="build", liq="thin", acct="none", legal="ordinary", outlook="cautious")),
]


def year(p: dict, idx: int, sale_prev: float | None = None) -> dict:
    """Fundamentals for the prior (idx=1) or current (idx=0) year from a profile."""
    at = p["at0"] * ((1 + p["at_g"]) if idx == 0 else 1.0)
    sale = (p["at0"] * p["s_at"]) * ((1 + p["g"]) if idx == 0 else 1.0)
    gm, nm, dso, dio, lev = p["gm"][idx], p["nm"][idx], p["dso"][idx], p["dio"][idx], p["lev"][idx]
    cogs = sale * (1 - gm)
    ni = sale * nm
    lt = at * lev
    dlc, dltt = at * p["std"], at * p["ltd"]
    ppegt = at * p["ppe"]
    row = {
        "at": at, "sale": sale, "act": at * p["act"], "ap": cogs * 45 / 365, "che": at * p["cash"], "cogs": cogs,
        "csho": p["csho"] * (1.0 if idx else 1.01), "dlc": dlc, "dltis": dltt * (0.05 if p["at_g"] < 0.2 else 0.5), "dltt": dltt,
        "dp": ppegt * 0.07, "ib": ni, "invt": cogs * dio / 365, "ivao": at * 0.004, "ivst": at * 0.002, "lct": at * p["act"] * 0.45 + dlc,
        "lt": lt, "ni": ni, "ppegt": ppegt, "pstk": 0.0, "re": at * p["re"], "rect": sale * dso / 365, "sstk": at * 0.002,
        "txp": max(ni, 0) * 0.15, "txt": max(ni, 0) * 0.35, "xint": (dlc + dltt) * 0.07, "prcc_f": p["px"] * (1.0 if idx == 0 else 0.92),
    }
    row["ceq"] = at - lt
    return {k: round(float(v), 2 if abs(v) < 1000 else 1) for k, v in row.items()}


# ------------------------------------------------------------------ text composition


def money(x: float) -> str:
    return f"${x:,.1f} million" if x >= 10 else f"${x:,.2f} million"


def pct(x: float) -> str:
    return f"{abs(x) * 100:.1f} percent"


def compose(p: dict, cur: dict, prev: dict) -> str:
    t = p["themes"]
    name = p["name"]
    sg = cur["sale"] / prev["sale"] - 1
    gm_c, gm_p = (cur["sale"] - cur["cogs"]) / cur["sale"], (prev["sale"] - prev["cogs"]) / prev["sale"]
    rg = cur["rect"] / prev["rect"] - 1 if prev["rect"] else 0
    ig = cur["invt"] / prev["invt"] - 1 if prev["invt"] else 0
    up = "increased" if sg >= 0 else "decreased"
    out = [f"ITEM 7. MANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS",
           f"Overview. {name} (the Company) is a fictional company created to demonstrate the VERITAS research prototype; it does not describe any real "
           f"business. This discussion should be read together with the consolidated financial statements and notes. The Company's fiscal year ends on December 31."]
    out.append({
        "steady": f"Net sales {up} {pct(sg)} to {money(cur['sale'])} from {money(prev['sale'])} in the prior year, reflecting stable volumes with the Company's established customers and modest price increases.",
        "rapid": f"Net sales {up} {pct(sg)} to {money(cur['sale'])} from {money(prev['sale'])} in the prior year. The growth was driven by new customer contracts signed late in the year, larger order sizes and our expansion into new markets. Management expects this rate of growth to continue.",
        "decline": f"Net sales {up} {pct(sg)} to {money(cur['sale'])} from {money(prev['sale'])}. The decline reflected weaker customer demand, the closure of underperforming locations and increased promotional activity by competitors.",
        "flat": f"Net sales {up} {pct(sg)} to {money(cur['sale'])}. Higher selling prices were offset by lower volumes as customers reduced purchases in response to economic uncertainty.",
        "tiny": f"Revenue was {money(cur['sale'])}, consisting of milestone payments under a collaboration agreement, compared with {money(prev['sale'])} in the prior year. We do not expect product revenue until after regulatory approval, which may not occur.",
        "acquisition": f"Net sales {up} {pct(sg)} to {money(cur['sale'])}. Most of the increase resulted from businesses acquired during the year; organic growth was modest. Comparisons with the prior year are affected by the timing of these acquisitions.",
        "recovering": f"Net sales {up} {pct(sg)} to {money(cur['sale'])} as comparable-location traffic stabilized following the changes made by our new management team.",
        "cyclical": f"Revenue {up} {pct(sg)} to {money(cur['sale'])} as charter rates recovered from the prior year's lows. Rates remain volatile and depend on global trade volumes and vessel supply.",
    }[t["sales"]])
    out.append({
        "costs": f"Gross profit was {pct(gm_c)} of net sales compared with {pct(gm_p)}. Productivity improvements offset higher raw material and labor costs.",
        "mix": f"Gross margin was {pct(gm_c)} compared with {pct(gm_p)} in the prior year, reflecting changes in product and service mix and higher costs to support growth.",
        "pressure": f"Gross margin declined to {pct(gm_c)} from {pct(gm_p)}. Input costs rose faster than we were able to raise prices, and we may not be able to recover these increases from customers.",
        "improving": f"Gross margin improved to {pct(gm_c)} from {pct(gm_p)}, which management attributes to favorable pricing, a better product mix and lower unit costs at our principal facility.",
        "rd": "Research and development expense increased as we advanced two programs into later-stage trials, and general expenses rose with additional personnel. We have incurred net losses since inception and expect to continue to do so.",
        "fuel": f"Gross margin was {pct(gm_c)} compared with {pct(gm_p)}. Fuel and purchased power costs are generally recovered through regulatory rate mechanisms with a time lag.",
        "recovery": f"Restaurant-level margin improved to {pct(gm_c)} from {pct(gm_p)} due to menu changes, lower food waste and reduced labor scheduling costs.",
        "rates": f"Gross margin was {pct(gm_c)} compared with {pct(gm_p)}; the change reflects higher charter rates against a largely fixed cost base.",
    }[t["margin"]])
    out.append({
        "normal": f"Accounts receivable were {money(cur['rect'])} compared with {money(prev['rect'])}, in line with sales. We believe the allowance for doubtful accounts is adequate.",
        "extended": f"Accounts receivable increased {pct(rg)} to {money(cur['rect'])} from {money(prev['rect'])}, which is greater than the increase in net sales. The increase resulted from larger year-end shipments and extended payment terms offered to certain new customers to secure orders. Collection of these balances is expected in the coming year, although there can be no assurance of this.",
        "slower": f"Accounts receivable were {money(cur['rect'])} compared with {money(prev['rect'])}; customers have been paying more slowly, and we increased the allowance for doubtful accounts.",
        "acquired": f"Accounts receivable increased to {money(cur['rect'])} from {money(prev['rect'])}, primarily as a result of receivables of acquired businesses.",
    }.get(t["recv"], f"Accounts receivable were {money(cur['rect'])} compared with {money(prev['rect'])}."))
    out.append({
        "normal": f"Inventories were {money(cur['invt'])} compared with {money(prev['invt'])}.",
        "build": f"Inventories increased {pct(ig)} to {money(cur['invt'])} from {money(prev['invt'])}, ahead of sales. We built inventory to support anticipated demand and to secure supply of key components; excess or obsolete inventory could require write-downs in future periods.",
        "none": "The Company does not carry significant inventories.",
    }[t["inv"]])
    out.append({
        "strong": f"Liquidity and Capital Resources. Cash and equivalents were {money(cur['che'])}, and we have substantial unused borrowing capacity. We believe cash from operations and available credit will be sufficient for our needs for the foreseeable future.",
        "adequate": f"Liquidity and Capital Resources. Cash and equivalents were {money(cur['che'])}. Total debt was {money(cur['dlc'] + cur['dltt'])}. We believe that cash generated by operations and borrowing capacity under our credit facility will be sufficient to fund operations for at least the next twelve months, although there can be no assurance that this will be the case.",
        "stretched": f"Liquidity and Capital Resources. Cash and equivalents were {money(cur['che'])} and total debt rose to {money(cur['dlc'] + cur['dltt'])} to fund acquisitions and working capital. Our credit agreement contains covenants that limit additional borrowing, and we may need additional financing.",
        "going_concern": f"Liquidity and Capital Resources. Cash was only {money(cur['che'])} and total debt was {money(cur['dlc'] + cur['dltt'])}. We were not in compliance with certain covenants, and our lenders have not agreed to waive them. These conditions raise substantial doubt about the Company's ability to continue as a going concern, and there can be no assurance that we will obtain waivers or alternative financing.",
        "runway": f"Liquidity and Capital Resources. Cash and investments were {money(cur['che'])}. Based on our current plans we believe these resources will fund operations for approximately the next fourteen months. We will need substantial additional capital, which may not be available on acceptable terms.",
        "refinanced": f"Liquidity and Capital Resources. During the year we refinanced our credit facility, extending maturities and reducing interest expense to {money(cur['xint'])}. Cash and equivalents were {money(cur['che'])}.",
        "covenants": f"Liquidity and Capital Resources. Total debt was {money(cur['dlc'] + cur['dltt'])}. Our loan agreements contain financial covenants, and a prolonged decline in charter rates could cause a breach unless amended.",
        "thin": f"Liquidity. Cash was {money(cur['che'])}. We rely on a bank line of credit that is subject to annual renewal and on advances from our principal shareholder.",
    }[t["liq"]])
    out.append({
        "none": "Critical Accounting Policies. Revenue is recognized when products are shipped or services are performed and collection is reasonably assured. Our most significant estimates relate to the allowance for doubtful accounts, inventory valuation and the recoverability of long-lived assets. Actual results could differ from these estimates.",
        "estimates": "Critical Accounting Policies. Revenue is recognized when delivery occurs and collection is probable. During the year we revised the estimated period over which certain license revenue is recognized and the estimates used for the allowance for doubtful accounts, which increased reported revenue and income for the year.",
        "impairment": "Critical Accounting Policies. We recorded impairment charges on store assets and goodwill during the year. Estimates of future cash flows involve significant judgment and could change materially if conditions deteriorate further.",
        "purchase": "Critical Accounting Policies. Acquisitions are accounted for using the purchase method; the allocation of purchase price to acquired assets and liabilities, including intangible assets and contingent consideration, requires significant management estimates.",
        "inventory": "Critical Accounting Policies. Inventories are stated at the lower of cost or market. We recorded additional reserves for excess and obsolete inventory and may need to record further write-downs if demand declines.",
        "revenue_policy": "Critical Accounting Policies. During the year management changed the timing of revenue recognition for certain multiple-element arrangements and revised the estimated useful lives of equipment and the reserve methodology for returns and doubtful accounts. These changes increased reported income. The Company's auditors have been informed of these changes.",
    }[t["acct"]])
    out.append({
        "ordinary": "Contingencies. The Company is a party to various legal proceedings arising in the ordinary course of business. In the opinion of management, their outcome is not expected to have a material adverse effect on the Company's financial position.",
        "creditors": "Contingencies. Several landlords and vendors have filed claims for unpaid amounts. We are negotiating settlements, but an unfavorable outcome could have a material adverse effect on our liquidity.",
        "regulatory": "Contingencies. Rates are subject to regulatory approval; an adverse rate decision or required capital spending could affect results. We are party to routine environmental and property proceedings.",
        "environmental": "Contingencies. We are subject to environmental regulations and have accrued amounts for remediation at certain sites; actual costs could differ materially from our estimates.",
        "patent": "Contingencies. We are defending a patent infringement claim; management believes the claim is without merit, but the outcome cannot be predicted.",
        "inquiry": "Contingencies. The Company received a request for information from a regulator regarding the timing of revenue recognition on certain transactions and is cooperating. The Company cannot predict the outcome of this inquiry, and a related shareholder lawsuit has been filed.",
    }[t["legal"]])
    out.append({
        "moderate": "Outlook. We expect moderate growth in the coming year, dependent on customer demand, raw material prices and general economic conditions.",
        "confident": "Outlook. Management is confident that the Company will achieve continued strong growth and expects results next year to exceed this year's performance.",
        "uncertain": "Outlook. Conditions remain uncertain. Results may be affected by customer demand, input costs and the availability of financing, and we cannot predict when conditions will improve.",
        "trials": "Outlook. Our results will depend on clinical trial outcomes and regulatory decisions that are inherently uncertain. Our product candidates may never be approved.",
        "integration": "Outlook. We intend to continue our acquisition strategy and expect to realize synergies from the integration of acquired businesses, although integration may be more costly or slower than expected.",
        "turnaround": "Outlook. We expect continued improvement from our turnaround plan, subject to consumer spending, commodity costs and our ability to hire and retain restaurant staff.",
        "cyclical": "Outlook. Earnings are highly sensitive to charter rates and fuel prices, which may change quickly and which we cannot control.",
        "cautious": "Outlook. We will continue to manage costs carefully and seek additional customers; results may vary significantly from quarter to quarter.",
    }[t["outlook"]])
    out.append(
        "Seasonality and Segments. The Company's quarterly results can fluctuate because of seasonal patterns in customer demand, the timing of large orders and the "
        "scheduling of maintenance and capital projects. Management evaluates performance on the basis of operating income by business segment and allocates "
        "resources accordingly. Corporate expenses are not allocated to segments. Sales to the Company's ten largest customers accounted for a significant share of "
        "net sales, and the loss of one or more of these customers could have an adverse effect on results of operations. The Company sells principally in North "
        "America, and sales outside the United States are denominated mainly in U.S. dollars, which limits exposure to foreign currency exchange rates.")
    out.append(
        "Recent Accounting Pronouncements and Employees. Management has reviewed recently issued accounting standards and does not expect their adoption to have a "
        "material effect on the Company's financial statements, although the disclosure requirements are expected to increase. The Company employs a workforce "
        "that includes salaried, hourly and, in some locations, unionized employees. Management considers its relations with employees to be satisfactory. Capital "
        "expenditures in the coming year are expected to be funded from operating cash flow and existing credit arrangements, and will be directed primarily toward "
        "maintaining existing facilities, improving efficiency and supporting planned growth. Dividends, if any, are determined by the board of directors based on "
        "earnings, capital requirements and restrictions in the Company's debt agreements.")
    out.append(
        "Market Risk and Other Matters. The Company is exposed to changes in interest rates on its variable-rate borrowings and to fluctuations in the prices of "
        "materials and services it purchases. Management monitors these exposures and, where appropriate, uses contractual arrangements to reduce them. The Company does "
        "not hold derivative instruments for trading purposes. Inflation has not had a material effect on the Company's results in recent years, although future "
        "changes in prices could affect costs and customer demand. This discussion contains forward-looking statements that involve risks and uncertainties, and "
        "actual results could differ materially from those anticipated. Readers should not place undue reliance on these statements, which speak only as of the date "
        "of this report. The Company's internal controls were evaluated by management and are described in Item 9A of this report.")
    return "\n\n".join(out)


def build() -> dict:
    companies = []
    for p in PROFILES:
        cur, prev = year(p, 0), year(p, 1)
        text = compose(p, cur, prev)
        if p.get("extra"):
            text += "\n\n" + p["extra"]
        entry = {"id": p["id"], "name": p["name"] + " (synthetic)", "description": p["desc"], "tags": p["tags"],
                 "financial_features": cur, "previous_year_features": prev, "mda_text": text}
        if p.get("ratios"):
            entry["supplied_ratios"] = p["ratios"]
        companies.append(entry)
    return {"disclaimer": "All companies are fictional and synthetic: inputs only. They are not real firms, not accusations, and not labelled as "
                          "fraud or non-fraud. The high-risk-band examples were built to contain the signals the models weight most (receivables and accrual growth, "
                          "size, acquisition and restatement language) to show what the models react to; they do not imply that a real filing like this is fraudulent. "
                          "Every score shown in the application is computed live by the trained models.",
            "companies": companies}


if __name__ == "__main__":
    data = build()
    OUT.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"wrote {OUT.name}: {len(data['companies'])} companies, text lengths {[len(c['mda_text']) for c in data['companies']]}")
