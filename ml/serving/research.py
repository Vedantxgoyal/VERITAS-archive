"""Saved research results and dataset facts, reshaped for reading.

Every number comes from a file the research pipeline wrote. Nothing is scored or fitted, and the test ledger
is not read. Splits and populations are kept apart: a figure never moves from one to another.
"""

import json
from pathlib import Path

MODEL_NAMES = {"fusion": "Financial + text", "baseline1": "Financial", "financial": "Financial", "baseline2_nlp": "MD&A text",
               "nlp": "MD&A text", "b0_altman_z": "Altman Z", "size_only": "Company size only",
               "b1_without_size": "Financial without size"}
# the learner actually used, shown after a model's name (the saved results record the choices)
ALGORITHMS = {"fusion": "stacked logistic regression", "financial": "logistic regression", "baseline1": "logistic regression",
              "nlp": "TF-IDF + logistic regression", "baseline2_nlp": "TF-IDF + logistic regression", "b0_altman_z": "fixed formula, benchmark",
              "size_only": "logistic regression", "b1_without_size": "logistic regression"}
MODEL_ORDER = ["fusion", "financial", "baseline1", "nlp", "baseline2_nlp", "b0_altman_z"]
METRICS = ("pr_auc", "roc_auc", *(f"{kind}_at_{k}pct" for k in (1, 5, 10) for kind in ("precision", "recall", "lift")))
SPLIT_ROLE = {
    "validation": "Used to choose model settings, so these figures are optimistic.",
    "test": "Held out; each model was scored on it once. These are the main results.",
    "late": "A later held-out period, scored once, to see whether results persist. Labels here are less complete.",
}


def _load(path: Path, missing: list[str]) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        missing.append(path.name)
        return None


def _intervals(analysis: dict | None, model: str) -> dict:
    """95% intervals saved for one model, by metric."""
    out = {}
    for metric, block in (analysis or {}).items():
        saved = block.get("models", {}).get(model) if isinstance(block, dict) else None
        if saved:
            out[metric] = saved["ci95"]
    return out


def _entry(model: str, values: dict, analysis: dict | None) -> dict:
    name = MODEL_NAMES.get(model, model)
    return {"id": model, "name": f"{name} ({ALGORITHMS[model]})" if model in ALGORITHMS else name,
            "metrics": {m: values.get(m) for m in METRICS}, "intervals": _intervals(analysis, model)}


def _comparisons(analysis: dict | None) -> list[dict]:
    out = []
    for metric, block in (analysis or {}).items():
        versus = block.get("versus_baseline") if isinstance(block, dict) else None
        for model, d in (versus or {}).items():
            if model != "baseline":
                out.append({"metric": metric, "model": MODEL_NAMES.get(model, model),
                            "baseline": MODEL_NAMES.get(versus["baseline"], versus["baseline"]),
                            "delta": d["delta"], "ci95": d["ci95"]})
    return out


def _split(name: str, models: dict[str, tuple[dict, dict | None]], comparisons: list[dict]) -> dict | None:
    """One split of one population. `models` maps an id to (saved metrics, saved interval block)."""
    if not models:
        return None
    ordered = sorted(models, key=lambda m: MODEL_ORDER.index(m) if m in MODEL_ORDER else len(MODEL_ORDER))
    first = models[ordered[0]][0]
    # every model of a split must have been scored on the same rows
    same = [m for m in ordered if (models[m][0].get("rows"), models[m][0].get("positives")) == (first.get("rows"), first.get("positives"))]
    return {"split": name, "role": SPLIT_ROLE[name], "rows": first.get("rows"), "positives": first.get("positives"),
            "prevalence": first.get("prevalence"), "models": [_entry(m, *models[m]) for m in same], "comparisons": comparisons}


VARIANT_NAMES = {"word": "Words and word pairs", "char": "Character patterns", "word+char": "Words and character patterns"}
FORM_NAMES = {"features": "Financial features plus the text score", "scores": "The two models' scores only"}


def _group(title: str, saved: dict, rule: str, options: list[tuple[str, float, bool]], difference: dict | None = None) -> dict:
    return {"title": title, "rows": saved["validation"]["rows"], "positives": saved["validation"]["positives"], "rule": rule,
            "options": [{"name": n, "pr_auc": v, "chosen": c} for n, v, c in sorted(options, key=lambda o: -o[1])],
            "difference": difference}


def _best(grid: list[dict], key: str) -> dict[str, float]:
    """The best validation PR-AUC of each choice of `key` over all its settings."""
    best: dict[str, float] = {}
    for row in grid:
        best[row[key]] = max(row["val_pr_auc"], best.get(row[key], 0.0))
    return best


def compared(text_tune: dict | None, all_tune: dict | None, nlp_tune: dict | None, fusion_tune: dict | None) -> list[dict]:
    """What was tried before a model was fixed. Validation figures only: no test result takes part."""
    groups = []
    for title, saved in (("Financial model, firm-years with usable text", text_tune), ("Financial model, all firm-years", all_tune)):
        if saved:
            s = saved["selection"]
            picked = s["chosen"]["family"]
            d = s["gbm_minus_lr_pr_auc"]
            groups.append(_group(
                title, saved,
                "Boosted trees replace logistic regression only if the whole 95% interval of their gain is above zero.",
                [("Logistic regression", s["best_lr"]["val_pr_auc"], picked == "lr"),
                 ("LightGBM (boosted trees)", s["best_gbm"]["val_pr_auc"], picked != "lr")],
                {"label": "LightGBM minus logistic regression", "delta": d["delta"], "ci95": d["ci95"]}))
    for title, saved, key, names in (("Text features", nlp_tune, "variant", VARIANT_NAMES),
                                     ("Way of combining numbers and text", fusion_tune, "form", FORM_NAMES)):
        if saved:
            picked = saved["selection"]["chosen"][key]
            groups.append(_group(title, saved, "The highest validation PR-AUC was chosen.",
                                 [(names.get(k, k), v, k == picked) for k, v in _best(saved["grid_results"], key).items()]))
    return groups


def models(results: Path, manifests: Path) -> dict:
    missing: list[str] = []
    load = lambda name: _load(results / f"{name}.json", missing)  # noqa: E731
    text_fin, nlp, fusion = load("baseline1_text_results"), load("baseline2_text_results"), load("fusion_text_results")
    all_fin = load("baseline1_financial_results")
    text_analysis, fusion_analysis = load("baseline1_text_analysis"), load("fusion_text_analysis")
    all_analysis = load("baseline1_financial_analysis")
    fusion_tune, text_tune, all_tune = load("fusion_text_tuning"), load("baseline1_text_tuning"), load("baseline1_financial_tuning")
    nlp_tune = load("baseline2_text_tuning")
    size, power, llm = load("size_control_text_validation"), load("power_analysis"), load("llm_feasibility")
    splits_manifest = _load(manifests / "splits_v1.json", missing)

    def held_out(split: str) -> tuple[dict, dict]:
        """(text population, all rows) for the test or late split."""
        text, everything = {}, {}
        fa = (fusion_analysis or {}).get("splits", {}).get(split)
        ta = (text_analysis or {}).get("splits", {}).get(split)
        if fusion:
            text["fusion"] = (fusion["splits"][split], fa)
        if text_fin:
            for m, values in text_fin["splits"][split].items():
                # the fusion analysis names the same financial model, so its intervals apply
                text[m] = (values, ta if m == "b0_altman_z" else (fa or ta))
        if nlp:
            text["baseline2_nlp"] = (nlp["splits"][split], fa)
        if all_fin:
            analysis = (all_analysis or {}).get("splits", {}).get(split)
            everything = {m: (values, analysis) for m, values in all_fin["splits"][split].items()}
        return text, everything

    text_splits, all_splits = [], []
    validation, boot = {}, None
    if fusion_tune:
        saved_boot = fusion_tune.get("validation_bootstrap")  # one block, for PR-AUC only
        boot = None if saved_boot is None else {"pr_auc": saved_boot}
        validation = {m: (v, boot) for m, v in fusion_tune["validation_metrics"].items()}
    if text_tune and "b0_altman_z" in text_tune["validation_metrics"]:
        validation["b0_altman_z"] = (text_tune["validation_metrics"]["b0_altman_z"], None)
    text_splits.append(_split("validation", validation, _comparisons(boot)))
    if all_tune:
        v = all_tune["validation_metrics"]
        found = {"baseline1": (v["chosen_model"], None), "b0_altman_z": (v["b0_altman_z"], None)}
        all_splits.append(_split("validation", found, []))
    for split in ("test", "late"):
        text, everything = held_out(split)
        text_splits.append(_split(split, text, _comparisons((fusion_analysis or {}).get("splits", {}).get(split))))
        all_splits.append(_split(split, everything, _comparisons((all_analysis or {}).get("splits", {}).get(split))))

    counts = (splits_manifest or {}).get("counts", {})
    training = lambda population: {  # noqa: E731
        "metrics": None, "note": "Training-set performance was not saved, so none is shown.",
        "fit_sets": {k: counts[population][f"fit_{k}"] for k in ("tuning", "final")} if population in counts else None}
    chosen = []
    for label, saved in (("Financial", text_fin), ("MD&A text", nlp), ("Financial + text", fusion)):
        if saved:
            c = saved["chosen"]
            kind = c.get("variant") or c.get("form") or c.get("family")
            chosen.append({"model": label, "kind": {"lr": "logistic regression", "word": "word 1-2-gram TF-IDF, logistic regression",
                                                    "features": "logistic regression on financial features and the text score"}.get(kind, kind),
                           "settings": c["params"], "fit_rows": saved["fit_set"]["rows"], "fit_positives": saved["fit_set"]["positives"],
                           "scored_at": saved["created_at"]})
    return {
        "populations": [
            {"id": "text", "name": "Firm-years with usable filing text (the models in this app)", "training": training("text"),
             "splits": [s for s in text_splits if s]},
            {"id": "financial", "name": "All firm-years (financial model only; not the model in this app)", "training": training("financial"),
             "splits": [s for s in all_splits if s]},
        ],
        "chosen": chosen,
        "compared": compared(text_tune, all_tune, nlp_tune, fusion_tune),
        "size_control": None if size is None else {
            "split": "validation", "caveat": size["caveat"], "rows": size["validation"]["rows"], "positives": size["validation"]["positives"],
            "models": [_entry(m, v, size.get("bootstrap")) for m, v in size["metrics"].items()]},
        "power": None if power is None else {
            "positives": power["composition"]["positives"], "firms": power["composition"]["firms"],
            "minimum_detectable": [{"correlation": float(k), **v} for k, v in power["minimum_detectable_80pct"].items()]},
        "llm": None if llm is None else {"model": llm["model"], "seconds_per_document": llm["per_document_s"]["mean"],
                                         "documents": llm["corpus"]["documents"]},
        "unavailable": missing,
    }


def dataset(manifests: Path, v2_report: Path) -> dict:
    missing: list[str] = []
    data, splits = _load(manifests / "dataset_v1.json", missing), _load(manifests / "splits_v1.json", missing)
    out: dict = {"version": None, "splits": None, "leakage_tests": None, "issues": [], "v2": None, "unavailable": missing}
    if data:
        steps = (("financial_rows", "All rows in the financial data"), ("fy1994_plus", "Fiscal year 1994 or later"),
                 ("cik_eligible", "Matched to an SEC identifier"), ("filing_found", "Filing found in the text corpus"),
                 ("text_eligible", "Usable MD&A text"))
        out["version"] = {
            "name": data["dataset_version"], "created_at": data["created_at"],
            "sources": {k: v for k, v in data["sources"].items() if isinstance(v, str)},
            "attrition": [{"step": label, "rows": data["counts"][k]["rows"], "positives": data["counts"][k]["positives"]} for k, label in steps],
            "positives_by_year": [{"fiscal_year": int(y), "positives": n} for y, n in data["text_eligible_positives_by_fyear"].items()],
        }
        out["issues"].append({"recorded": "when dataset_v1 was built; later steps addressed some of these", "items": data["unresolved_issues"]})
    if splits:
        out["splits"] = {
            "name": splits["splits_version"], "created_at": splits["created_at"], "periods": splits["rules"]["periods"],
            "excluded": splits["rules"]["excluded"], "purge": splits["rules"]["purge"], "counts": splits["counts"],
            "protocol": splits["protocol"], "file_sha256": splits["output"]["sha256"],
        }
        tests = splits["tests"]
        out["leakage_tests"] = {"summary": tests["summary"], "tests": [
            {"name": name, "outcome": t["outcome"], "reason": t.get("reason")} for name, t in tests["tests"].items()]}
        out["issues"].append({"recorded": "when the splits were frozen", "items": splits["unresolved_issues"]})
    report = _load(v2_report, missing)
    if report:
        out["v2"] = {"status": "stopped" if not all(g["met"] for g in report["gate"].values()) else "counted",
                     "gate": [{"set": k, **v} for k, v in report["gate"].items()]}
    return out
