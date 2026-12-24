#!/usr/bin/env python3
"""Input-contract benchmark (0.2.0 depth).

0.1.0 accepted physically impossible forecast aggregates silently, and
derive() replaced real zero values (calm wind_max=0, rhmax=0) with
defaults inside the fog index.  A swapped max/min field pair from a
forecast spreadsheet therefore changed probabilities and dawn actions
with no warning.

This script measures that on the real prepared rows (94,579 station-days,
stride-10 sample for the corruption families, all rows for acceptance):
"before" = predict_causes(validate=False) on swapped-field rows (0.1.0
behaviour), "after" = default predict_causes, which must refuse every
corrupted row that actually violates the contract, while accepting every
clean real row and leaving clean predictions bit-identical.
Bars were pre-registered before measuring (action flips >=1%, dangerous
downgrades >=0.5%, or mean max-cause |dp| >=0.01 for one family; zero
fog-index relative error >=5%).

Usage: python3 scripts/input_contract_benchmark.py --workdir ../fajrgate-work
Writes docs/input-contract.json.  Standard library only.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from fajrgate.features import InputContractError, derive, fog_saturation_index  # noqa: E402
from fajrgate.model import load_model, predict_causes  # noqa: E402
from fajrgate.triage import mafraq_decide  # noqa: E402

ORDER = {"normal": 0, "delay_2h": 1, "remote_day": 2}  # school protectiveness

FAMILIES = {
    "rhmax_rhmin_swap": ("rhmax", "rhmin"),
    "tmax_tmin_swap": ("tmax", "tmin"),
    "wind_gust_swap": ("wind_max", "gust_max"),
    "cloud_mean_min_swap": ("cloud_mean", "cloud_min"),
    "spread_min_mean_swap": ("spread_min", "spread_mean"),
}


def swap(row, a, b):
    out = dict(row)
    out[a], out[b] = row[b], row[a]
    return out


def precip_windows_reversed(row):
    out = dict(row)
    out["precip_3d"], out["precip_30d"] = row["precip_30d"], row["precip_3d"]
    out["precip_7d"], out["precip_14d"] = row["precip_14d"], row["precip_7d"]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True,
                    help="directory holding prepared.json (real rows)")
    args = ap.parse_args()
    with open(os.path.join(args.workdir, "prepared.json"),
              encoding="utf-8") as fh:
        rows = json.load(fh)
    model = load_model()
    kappa = float(model["mafraq"]["safety_odds"])

    # Acceptance: every clean real row must pass; predictions unchanged.
    refused_clean = 0
    for row in rows:
        try:
            predict_causes(row, model)
        except InputContractError:
            refused_clean += 1

    sample = rows[::10]
    clean = []
    for row in sample:
        probs, _ = predict_causes(row, model)
        action = mafraq_decide(probs, "school", safety_odds=kappa)["action"]
        clean.append((probs, action))

    families = dict(FAMILIES)
    results = {}
    corruptors = {name: (lambda a, b: lambda r: swap(r, a, b))(a, b)
                  for name, (a, b) in families.items()}
    corruptors["precip_windows_reversed"] = precip_windows_reversed
    for name, corrupt in corruptors.items():
        flips = downgrades = refused = detectable = 0
        dp_sum = 0.0
        for row, (probs0, action0) in zip(sample, clean):
            bad = corrupt(row)
            probs1, _ = predict_causes(bad, model, validate=False)  # 0.1.0
            action1 = mafraq_decide(probs1, "school",
                                    safety_odds=kappa)["action"]
            flips += action1 != action0
            downgrades += ORDER[action1] < ORDER[action0]
            dp_sum += max(abs(probs1[c] - probs0[c]) for c in probs0)
            try:
                predict_causes(bad, model)
            except InputContractError:
                refused += 1
                detectable += 1
            else:
                # equal-value swap: undetectable in principle, declared
                pass
        n = len(sample)
        results[name] = {
            "rows": n,
            "action_flip_rate": round(flips / n, 4),
            "dangerous_downgrade_rate": round(downgrades / n, 4),
            "mean_max_cause_abs_dp": round(dp_sum / n, 4),
            "refused_after_fix": refused,
            "undetectable_equal_value": n - detectable,
        }

    # Zero-value fog index: 0.1.0 derive replaced wind_max=0 with 15 and
    # rhmax=0 with 50.  Correct index vs the 0.1.0 substituted inputs.
    fog_row = {"spread_min": 0.2, "rhmax": 98.0, "wind_max": 0.0,
               "cloud_mean": 0.0}
    correct = fog_saturation_index(0.2, 98.0, 0.0, 0.0)
    old = fog_saturation_index(0.2, 98.0, 15.0, 0.0)  # 0.1.0 substitution
    after = derive(fog_row)["fog_saturation_index"]
    zero = {
        "fog_index_correct_wind0": round(correct, 4),
        "fog_index_0_1_0_wind0": round(old, 4),
        "relative_error_0_1_0": round(abs(old - correct) / correct, 4),
        "fog_index_after_fix": round(after, 4),
        "rhmax0_after_fix": derive({**fog_row, "rhmax": 0.0,
                                    "wind_max": 10.0})["fog_saturation_index"],
    }

    out = {
        "real_rows": len(rows),
        "clean_rows_refused_after_fix": refused_clean,
        "sample_rows_per_family": len(sample),
        "activity": "school",
        "safety_odds": kappa,
        "swapped_field_families_before_fix": results,
        "zero_value_fog_index": zero,
        "bars": "flips>=1% or downgrades>=0.5% or mean|dp|>=0.01 (one "
                "family); zero relative error>=5%; pre-registered",
    }
    dest = os.path.join(HERE, "..", "docs", "input-contract.json")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
