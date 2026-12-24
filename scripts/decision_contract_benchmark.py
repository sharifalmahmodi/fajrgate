#!/usr/bin/env python3
"""Decision-contract benchmark (0.3.0 depth).

0.2.0 contracted the forecast aggregates; the MAFRAQ decision layer was
never contracted.  A missing/typo'd cause probability defaulted to 0
(empty probs = confident clear day), percent-scale probabilities were
clamped to equal thirds, NaN dust became 1.0, kappa=NaN/negative
silently switched the calibrated safety inflation off, NaN costs made
the unprotected action win, and a typo'd --fail-on-action CI gate never
tripped.

This script measures that on the real prepared rows (94,579
station-days, stride-10 sample as in the 0.2.0 benchmark): cause
probabilities come from the shipped model on real rows (disclosed:
shipped-model probabilities, not LOSO -- this measures decision-layer
corruption, not model skill).  "Before" = mafraq_decide(validate=False),
the exact 0.2.0 silent clamping/defaulting; "after" = the default,
which must refuse every corrupted decision input by name while leaving
every clean decision identical.  Bars were pre-registered before
measuring (fajrgate-decision-work/preregistration.md): one corruption
family flipping >=1% of school actions or >=0.5% dangerous downgrades;
>=10 declared invalid decision inputs silently accepted by 0.2.0; typo
gate trips 0% where the correct gate trips >0%.

Usage: python3 scripts/decision_contract_benchmark.py --workdir ../fajrgate-work
Writes docs/decision-contract.json.  Standard library only.
"""
import argparse
import contextlib
import io
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from fajrgate.cli import main as cli_main  # noqa: E402
from fajrgate.model import load_model, predict_causes  # noqa: E402
from fajrgate.triage import DecisionContractError, mafraq_decide  # noqa: E402

ORDER = {"normal": 0, "delay_2h": 1, "remote_day": 2}  # school protectiveness
NAN, INF = float("nan"), float("inf")
BASE = {"dust": 0.2, "fog": 0.05, "rain": 0.02}

# Declared invalid decision inputs (synthetic grid, disclosed).
INVALID = {
    "empty_probs": lambda v: mafraq_decide({}, "school", validate=v),
    "missing_dust": lambda v: mafraq_decide({"fog": 0.9, "rain": 0.0}, "school", validate=v),
    "typo_cause_dustt": lambda v: mafraq_decide({"dustt": 0.9, "fog": 0.0, "rain": 0.0}, "school", validate=v),
    "extra_cause_clear": lambda v: mafraq_decide({**BASE, "clear": 0.7}, "school", validate=v),
    "nan_dust": lambda v: mafraq_decide({**BASE, "dust": NAN}, "school", validate=v),
    "inf_fog": lambda v: mafraq_decide({**BASE, "fog": INF}, "school", validate=v),
    "percent_scale": lambda v: mafraq_decide({"dust": 68, "fog": 2, "rain": 8}, "school", validate=v),
    "negative_dust": lambda v: mafraq_decide({**BASE, "dust": -0.5}, "school", validate=v),
    "bool_dust": lambda v: mafraq_decide({**BASE, "dust": True}, "school", validate=v),
    "string_dust": lambda v: mafraq_decide({**BASE, "dust": "0.9"}, "school", validate=v),
    "probs_not_dict": lambda v: mafraq_decide([0.2, 0.05, 0.02], "school", validate=v),
    "kappa_nan": lambda v: mafraq_decide(BASE, "school", safety_odds=NAN, validate=v),
    "kappa_negative": lambda v: mafraq_decide(BASE, "school", safety_odds=-5, validate=v),
    "kappa_below_1": lambda v: mafraq_decide(BASE, "school", safety_odds=0.5, validate=v),
    "kappa_inf": lambda v: mafraq_decide(BASE, "school", safety_odds=INF, validate=v),
    "delta_nan": lambda v: mafraq_decide(BASE, "school", delta_dust=NAN, validate=v),
    "delta_negative": lambda v: mafraq_decide(BASE, "school", delta_dust=-0.2, validate=v),
    "delta_above_1": lambda v: mafraq_decide(BASE, "school", delta_dust=1.5, validate=v),
    "margin_nan": lambda v: mafraq_decide(BASE, "school", conflict_margin=NAN, validate=v),
    "margin_negative": lambda v: mafraq_decide(BASE, "school", conflict_margin=-0.1, validate=v),
    "unknown_activity": lambda v: mafraq_decide(BASE, "hospital", validate=v),
    "costs_nan": lambda v: mafraq_decide(
        {"dust": 0.9, "fog": 0.0, "rain": 0.0}, "school", validate=v,
        costs={"school": {"normal": {"dust": NAN, "fog": 0, "rain": 0, "clear": 0},
                          "remote_day": {"dust": 1, "fog": 3, "rain": 2, "clear": 3}}}),
    "costs_missing_state": lambda v: mafraq_decide(
        BASE, "school", validate=v,
        costs={"school": {"normal": {"dust": 10}}}),
    "costs_negative": lambda v: mafraq_decide(
        BASE, "school", validate=v,
        costs={"school": {"normal": {"dust": -10, "fog": 0, "rain": 0, "clear": 0}}}),
    "costs_unknown_action": lambda v: mafraq_decide(
        BASE, "school", validate=v,
        costs={"school": {"close_everything": {"dust": 1, "fog": 1, "rain": 1, "clear": 1}}}),
}


def classify(fn, validate):
    try:
        fn(validate)
        return "silent"
    except DecisionContractError:
        return "named_refusal"
    except Exception as exc:  # bare KeyError/TypeError crash in 0.2.0
        return f"bare_crash:{type(exc).__name__}"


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
    sample = rows[::10]

    clean_probs, clean_actions = [], []
    for row in sample:
        probs, _ = predict_causes(row, model)
        clean_probs.append(probs)
        clean_actions.append(
            mafraq_decide(probs, "school", safety_odds=kappa)["action"])

    # Valid inputs must be unchanged by the contract.
    changed_clean = sum(
        mafraq_decide(p, "school", safety_odds=kappa, validate=False)["action"] != a
        for p, a in zip(clean_probs, clean_actions))

    families = {
        "percent_scale_probs": lambda p: (
            {c: 100.0 * p[c] for c in p}, {"safety_odds": kappa}),
        "dust_key_dropped": lambda p: (
            {c: p[c] for c in ("fog", "rain")}, {"safety_odds": kappa}),
        "dust_nan": lambda p: (
            {**p, "dust": NAN}, {"safety_odds": kappa}),
        "kappa_nan_safety_off": lambda p: (dict(p), {"safety_odds": NAN}),
    }
    fam_out = {}
    for name, corrupt in families.items():
        flips = downgrades = upgrades = refused_after = 0
        for probs, clean in zip(clean_probs, clean_actions):
            bad, kw = corrupt(probs)
            before = mafraq_decide(bad, "school", validate=False, **kw)["action"]
            if before != clean:
                flips += 1
                if ORDER[before] < ORDER[clean]:
                    downgrades += 1
                else:
                    upgrades += 1
            try:
                mafraq_decide(bad, "school", **kw)
            except DecisionContractError:
                refused_after += 1
        n = len(sample)
        fam_out[name] = {
            "flips": flips, "flip_share": round(flips / n, 4),
            "dangerous_downgrades": downgrades,
            "downgrade_share": round(downgrades / n, 4),
            "upgrades": upgrades, "refused_after": refused_after,
        }

    gate_trips_correct = sum(a == "remote_day" for a in clean_actions)
    gate_trips_typo_before = sum(a == "remote-dya" for a in clean_actions)
    example = os.path.join(HERE, "..", "examples", "amman-dust-day.json")
    with contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(io.StringIO()):
        typo_exit_after = cli_main(["assess", "--input", example,
                                    "--activity", "school",
                                    "--fail-on-action", "remote-dya"])
        correct_exit_after = cli_main(["assess", "--input", example,
                                       "--activity", "school", "--json",
                                       "--fail-on-action", "remote_day"])

    grid = {name: {"before": classify(fn, False), "after": classify(fn, True)}
            for name, fn in INVALID.items()}
    silent_before = sum(g["before"] == "silent" for g in grid.values())
    named_after = sum(g["after"] == "named_refusal" for g in grid.values())

    out = {
        "rows_total": len(rows), "sample_rows": len(sample),
        "activity": "school", "calibrated_kappa": kappa,
        "probabilities": "shipped model on real rows (not LOSO; "
                         "decision-layer corruption measurement)",
        "clean_decisions_changed_by_contract": changed_clean,
        "families_before_0_2_0": fam_out,
        "fail_on_action_gate": {
            "correct_name_trips_in_sample": gate_trips_correct,
            "typo_name_trips_before": gate_trips_typo_before,
            "typo_exit_after": typo_exit_after,
            "correct_exit_after_on_dust_example": correct_exit_after,
        },
        "invalid_grid": grid,
        "invalid_silent_before": silent_before,
        "invalid_named_refusal_after": named_after,
        "invalid_total": len(grid),
        "preregistered_bars": {
            "family_flip_share>=0.01_or_downgrade_share>=0.005": any(
                f["flip_share"] >= 0.01 or f["downgrade_share"] >= 0.005
                for f in fam_out.values()),
            "silent_invalid>=10": silent_before >= 10,
            "typo_gate_0_while_correct>0": (
                gate_trips_typo_before == 0 and gate_trips_correct > 0),
        },
    }
    dest = os.path.join(HERE, "..", "docs", "decision-contract.json")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
        fh.write("\n")

    print(f"Decision-contract benchmark: {len(sample)} real sampled days "
          f"(of {len(rows)}), school, kappa={kappa}")
    print(f"clean decisions changed by contract: {changed_clean}")
    for name, f in fam_out.items():
        print(f"  {name:<24} flips {f['flip_share']:.1%}  "
              f"dangerous downgrades {f['downgrade_share']:.2%}  "
              f"upgrades {f['upgrades']}  refused after {f['refused_after']}")
    print(f"  fail-on gate: correct trips {gate_trips_correct}, "
          f"typo trips before {gate_trips_typo_before}, "
          f"typo exit after {typo_exit_after}, "
          f"correct exit after {correct_exit_after}")
    print(f"  invalid grid: {silent_before}/{len(grid)} silently accepted "
          f"before, {named_after}/{len(grid)} named refusals after")
    print(f"  bars: {out['preregistered_bars']}")
    print(f"wrote {dest}")


if __name__ == "__main__":
    main()
