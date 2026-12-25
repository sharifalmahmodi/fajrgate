"""FajrGate command line: assess one place-day, or batch a CSV of days."""
from __future__ import annotations

import argparse
import csv
import json
import sys

from .features import CAUSES, InputContractError
from .model import ModelContractError, load_model, model_fingerprint, predict_causes
from .report import html_sheet, text_sheet
from .triage import ACTION_LABELS, COSTS, DecisionContractError, mafraq_decide


def _assess_row(row: dict, activities: list[str], model: dict,
                safety_odds: float | None = None) -> dict:
    probs, filled = predict_causes(row, model)
    kappa = float(model.get("mafraq", {}).get("safety_odds", 1.0)) \
        if safety_odds is None else safety_odds
    decisions = [mafraq_decide(probs, a, safety_odds=kappa) for a in activities]
    return {"probabilities": {c: round(probs[c], 4) for c in CAUSES},
            "decisions": decisions, "filled_inputs": filled}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fajrgate",
        description="Dawn low-visibility cause triage: dust vs fog vs rain, "
                    "with activity actions (school / road / outdoor work).")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("assess", help="assess one place-day from a JSON input file")
    p.add_argument("--input", required=True, help="JSON file with forecast aggregates (see examples/)")
    p.add_argument("--place", default="Place")
    p.add_argument("--date", default="")
    p.add_argument("--activity", action="append", choices=sorted(COSTS),
                   help="repeatable; default: all three")
    p.add_argument("--html", help="also write an Arabic RTL dawn sheet to this path")
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    p.add_argument("--fail-on-action", help="exit 2 if any decision equals this action (CI gate)")
    p.add_argument("--safety-odds", type=float, default=None,
                   help="MAFRAQ dust safety odds multiplier kappa (default: calibrated model value)")
    p.add_argument("--no-safety", action="store_true",
                   help="pure cost-optimal mode (kappa=1); missed-dust rate rises - see docs/algorithms.md")

    b = sub.add_parser("batch", help="score a CSV of place-days (one row per day)")
    b.add_argument("--input", required=True)
    b.add_argument("--activity", default="school", choices=sorted(COSTS))
    b.add_argument("--out", help="write CSV here instead of stdout")

    sub.add_parser("model-info", help="print model provenance and fingerprint")
    args = parser.parse_args(argv)
    model = load_model()

    if args.command == "model-info":
        info = {k: model.get(k) for k in ("version", "trained_on", "stations", "days",
                                          "physics", "mafraq")}
        info["fingerprint"] = model_fingerprint(model)
        info["sha256"] = model.get("sha256")
        info["heads"] = {c: {"stumps": len(model["heads"][c]["stumps"])} for c in CAUSES}
        print(json.dumps(info, indent=2))
        return 0

    if args.command == "assess":
        if args.fail_on_action and args.fail_on_action not in ACTION_LABELS:
            # A typo'd gate name would never match a decision and the CI
            # gate would silently pass forever (0.3.0 decision contract).
            print(f"fajrgate: unknown --fail-on-action {args.fail_on_action!r} "
                  f"(known: {sorted(ACTION_LABELS)})", file=sys.stderr)
            return 3
        with open(args.input, encoding="utf-8") as fh:
            row = json.load(fh)
        if not isinstance(row, dict):
            print(f"fajrgate: input JSON must be an object of forecast "
                  f"aggregates, got {type(row).__name__}", file=sys.stderr)
            return 3
        activities = args.activity or sorted(COSTS)
        kappa = 1.0 if args.no_safety else args.safety_odds
        try:
            result = _assess_row(row, activities, model, safety_odds=kappa)
        except (InputContractError, DecisionContractError, ModelContractError) as exc:
            print(f"fajrgate: {exc}", file=sys.stderr)
            return 3
        result.update({"place": args.place, "date": args.date,
                       "model_fingerprint": model_fingerprint(model)})
        if args.html:
            with open(args.html, "w", encoding="utf-8") as fh:
                fh.write(html_sheet(args.place, args.date, result["probabilities"],
                                    result["decisions"], result["filled_inputs"],
                                    model_fingerprint=model_fingerprint(model)))
        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            print(text_sheet(args.place, args.date, result["probabilities"],
                             result["decisions"], result["filled_inputs"],
                             model_fingerprint=model_fingerprint(model)))
        if args.fail_on_action and any(d["action"] == args.fail_on_action
                                       for d in result["decisions"]):
            return 2
        return 0

    if args.command == "batch":
        with open(args.input, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        out_rows = []
        for row in rows:
            clean = {}
            for k, v in row.items():
                if v is None or (isinstance(v, str) and not v.strip()):
                    clean[k] = None  # empty cell = missing, median-filled
                    continue
                try:
                    clean[k] = float(v)
                except (TypeError, ValueError):
                    clean[k] = v
            try:
                result = _assess_row(clean, [args.activity], model)
            except (InputContractError, DecisionContractError, ModelContractError) as exc:
                print(f"fajrgate: row {len(out_rows) + 2}: {exc}",
                      file=sys.stderr)
                return 3
            d = result["decisions"][0]
            out_rows.append({"place": row.get("place", ""), "date": row.get("date", ""),
                             **{f"p_{c}": result["probabilities"][c] for c in CAUSES},
                             "action": d["action"], "conflict": d["conflict"]})
        fh = open(args.out, "w", newline="", encoding="utf-8") if args.out else sys.stdout
        writer = csv.DictWriter(fh, fieldnames=list(out_rows[0].keys()) if out_rows else
                                ["place", "date", "p_dust", "p_fog", "p_rain", "action", "conflict"])
        writer.writeheader()
        writer.writerows(out_rows)
        if args.out:
            fh.close()
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
