#!/usr/bin/env python3
"""Artifact-integrity benchmark (0.4.0 depth).

0.3.0 load_model checked only the feature list and predict_causes accepted
any model dict: heads/stumps/Platt/medians/physics/mafraq were unvalidated
and there was no checksum, so a corrupted or swapped artifact scored
silently.  This script applies a declared one-field mutation grid to the
shipped artifact on the real Amman dust example.  "Before" is a labelled
in-script reproduction of the 0.3.0 scoring path (features check only);
"after" is validate_model (schema, then embedded sha256).  Schema-only
refusals are counted separately from checksum refusals -- neither layer
is claimed to do the other's job.  Bars pre-registered before measuring
(fajrgate-artifact-work/preregistration.md).  Writes
docs/artifact-integrity.json.  Standard library only.
"""
import copy
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from fajrgate.features import CAUSES, FEATURES, derive  # noqa: E402
from fajrgate.model import (  # noqa: E402
    ModelContractError, _sigmoid, load_model, predict_causes, validate_model)
from fajrgate.report import text_sheet  # noqa: E402
from fajrgate.triage import mafraq_decide  # noqa: E402

ORDER = {"normal": 0, "delay_2h": 1, "remote_day": 2}
NAN, INF = float("nan"), float("inf")


def legacy_predict(row, model):
    """Labelled reproduction of 0.3.0 predict_causes scoring (no artifact
    validation beyond the feature-list check in load_model)."""
    if model.get("features") != FEATURES:
        raise ValueError("features mismatch")
    phys = model.get("physics", {})
    full = derive(row, u0=phys.get("u0", 9.0), beta=phys.get("beta", 0.055))
    medians = model["medians"]
    values = {}
    for name in FEATURES:
        v = full.get(name)
        if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
            values[name] = float(medians[name])
        else:
            values[name] = float(v)
    probs = {}
    for cause in CAUSES:
        head = model["heads"][cause]
        score = float(head["init"])
        for stump in head["stumps"]:
            score += stump["left"] if values[stump["feature"]] <= stump["threshold"] else stump["right"]
        platt = head["platt"]
        probs[cause] = _sigmoid(platt["a"] * score + platt["b"])
    return probs


def mutations():
    def m(fn):
        return fn
    return {
        "platt_a_negated_dust": m(lambda x: x["heads"]["dust"]["platt"].update(a=-x["heads"]["dust"]["platt"]["a"])),
        "platt_a_zero_dust": m(lambda x: x["heads"]["dust"]["platt"].update(a=0)),
        "init_minus20_dust": m(lambda x: x["heads"]["dust"].update(init=-20)),
        "stumps_empty_dust": m(lambda x: x["heads"]["dust"].update(stumps=[])),
        "stumps_left_right_swapped_dust": m(lambda x: [s.update(left=s["right"], right=s["left"]) for s in x["heads"]["dust"]["stumps"]]),
        "threshold_nan_first_dust": m(lambda x: x["heads"]["dust"]["stumps"][0].update(threshold=NAN)),
        "threshold_string_first_dust": m(lambda x: x["heads"]["dust"]["stumps"][0].update(threshold="0")),
        "stump_feature_unknown": m(lambda x: x["heads"]["dust"]["stumps"][0].update(feature="wind_speed_typo")),
        "head_missing_fog": m(lambda x: x["heads"].pop("fog")),
        "head_extra_clear": m(lambda x: x["heads"].update(clear=copy.deepcopy(x["heads"]["dust"]))),
        "median_missing_rhmax": m(lambda x: x["medians"].pop("rhmax")),
        "median_nan_rhmax": m(lambda x: x["medians"].update(rhmax=NAN)),
        "median_string_rhmax": m(lambda x: x["medians"].update(rhmax="50")),
        "physics_u0_negative": m(lambda x: x["physics"].update(u0=-6.0)),
        "physics_beta_nan": m(lambda x: x["physics"].update(beta=NAN)),
        "physics_missing": m(lambda x: x.pop("physics")),
        "mafraq_safety_odds_below1": m(lambda x: x["mafraq"].update(safety_odds=0.5)),
        "mafraq_safety_odds_nan": m(lambda x: x["mafraq"].update(safety_odds=NAN)),
        "mafraq_missing": m(lambda x: x.pop("mafraq")),
        "features_reordered": m(lambda x: x.update(features=list(reversed(x["features"])))),
        "unknown_top_key": m(lambda x: x.update(backdoor=True)),
        "version_empty": m(lambda x: x.update(version="")),
        "days_zero": m(lambda x: x.update(days=0)),
        "stations_empty": m(lambda x: x.update(stations=[])),
        "checksum_tampered": m(lambda x: x.update(sha256="0" * 64)),
        "init_shifted_schema_valid": m(lambda x: x["heads"]["dust"].update(init=x["heads"]["dust"]["init"] - 3)),
    }


def main():
    model = load_model()
    with open(os.path.join(HERE, "..", "examples", "amman-dust-day.json"),
              encoding="utf-8") as fh:
        row = json.load(fh)
    clean_probs, _ = predict_causes(row, model)
    kappa = float(model["mafraq"]["safety_odds"])
    clean_action = mafraq_decide(clean_probs, "school", safety_odds=kappa)["action"]
    legacy_clean = legacy_predict(row, model)

    grid = {}
    for name, mutate in mutations().items():
        bad = copy.deepcopy(model)
        mutate(bad)
        entry = {}
        try:
            probs = legacy_predict(row, bad)
            # legacy CLI read kappa from artifact with default 1.0
            k = float(bad.get("mafraq", {}).get("safety_odds", 1.0))
            try:
                action = mafraq_decide(probs, "school", safety_odds=k,
                                       validate=False)["action"]
            except Exception as exc:
                action = f"bare_crash:{type(exc).__name__}"
            entry.update(before="silent", p_dust=round(probs["dust"], 4),
                         school_action=action,
                         less_protective=bool(
                             action in ORDER and ORDER[action] < ORDER[clean_action]),
                         p_dust_drop=round(clean_probs["dust"] - probs["dust"], 4))
        except Exception as exc:
            entry.update(before=f"bare_crash:{type(exc).__name__}",
                         less_protective=False, p_dust_drop=0.0)
        try:
            validate_model(bad, check_checksum=False)
            entry["schema"] = "accepted"
        except ModelContractError:
            entry["schema"] = "named_refusal"
        try:
            validate_model(bad)
            entry["after"] = "accepted"
        except ModelContractError as exc:
            entry["after"] = ("checksum_refusal" if "sha256" in str(exc)
                              else "named_refusal")
        grid[name] = entry

    silent = sum(g["before"] == "silent" for g in grid.values())
    harmful = sum(g["before"] == "silent" and (g["less_protective"]
                                               or g["p_dust_drop"] >= 0.3)
                  for g in grid.values())
    schema_refused = sum(g["schema"] == "named_refusal" for g in grid.values())
    after_refused = sum(g["after"] != "accepted" for g in grid.values())
    decisions = [mafraq_decide(clean_probs, "school", safety_odds=kappa)]
    dated = text_sheet("Amman", "2025-04-30", clean_probs, decisions,
                       model_fingerprint="TESTFP")
    undated = text_sheet("Amman", "", clean_probs, decisions,
                         model_fingerprint="TESTFP")
    out = {
        "example": "examples/amman-dust-day.json (real ERA5 aggregates, METAR dust day)",
        "clean_p_dust": round(clean_probs["dust"], 4),
        "clean_school_action": clean_action,
        "clean_legacy_identical": legacy_clean == clean_probs,
        "grid": grid,
        "silent_before": silent,
        "harmful_silent_before": harmful,
        "schema_refused": schema_refused,
        "after_refused": after_refused,
        "total": len(grid),
        "sheet_dated_has_fingerprint_and_validity": (
            "Model fingerprint: TESTFP" in dated and "Valid for: 2025-04-30" in dated),
        "sheet_undated_declared": "date not supplied" in undated,
        "preregistered_bars": {
            "B1_silent>=10": silent >= 10,
            "B2_harmful>=3": harmful >= 3,
            "B3_after_refuses_all": after_refused == len(grid),
            "B4_clean_identical": legacy_clean == clean_probs,
            "B5_sheet_fingerprint_validity": (
                "Model fingerprint: TESTFP" in dated
                and "date not supplied" in undated),
        },
        "note": "Headline LOSO metrics unchanged, declared not re-run; "
                "model values unchanged, only sha256 field added.",
    }
    dest = os.path.join(HERE, "..", "docs", "artifact-integrity.json")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
        fh.write("\n")
    print(json.dumps({k: v for k, v in out.items() if k != "grid"}, indent=2))
    for name, g in grid.items():
        print(name, g)


if __name__ == "__main__":
    main()
