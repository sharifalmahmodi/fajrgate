"""FajrGate command line: assess one place-day, or batch a CSV of days."""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import sys

from .features import CAUSES, FEATURES, InputContractError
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


def _fail(message: str) -> int:
    print(f"fajrgate: {message}", file=sys.stderr)
    return 3


def _valid_date(value: str) -> bool:
    """A real calendar date in exact YYYY-MM-DD form (0.5.0 door contract:
    ``--date next-tuesday`` used to print on the dawn sheet as its
    valid-for date)."""
    try:
        parsed = datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return parsed.isoformat() == value


def _csv_safe(value: str) -> str:
    """Neutralise spreadsheet formula injection in echoed place/date cells:
    a leading =, +, -, @ (or tab/CR before them) is prefixed with a quote
    so the scored CSV cannot execute as a formula when opened (0.5.0;
    0.4.0 passed ``=2+5+cmd|...`` through verbatim)."""
    if value and value.lstrip("\t\r")[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value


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
            return _fail(f"unknown --fail-on-action {args.fail_on_action!r} "
                         f"(known: {sorted(ACTION_LABELS)})")
        if args.no_safety and args.safety_odds is not None:
            # 0.4.0 silently resolved this to kappa=1, discarding the
            # explicitly requested safety odds (0.5.0 door contract).
            return _fail("--safety-odds and --no-safety conflict; "
                         "pass only one")
        if args.date and not _valid_date(args.date):
            return _fail(f"--date {args.date!r} is not a real YYYY-MM-DD date")
        if not args.place.strip():
            return _fail("--place must not be empty")
        try:
            with open(args.input, encoding="utf-8") as fh:
                row = json.load(fh)
        except OSError as exc:
            return _fail(f"cannot read input {args.input!r}: {exc.strerror or exc}")
        except json.JSONDecodeError as exc:
            return _fail(f"input {args.input!r} is not valid JSON: {exc}")
        if not isinstance(row, dict):
            return _fail(f"input JSON must be an object of forecast "
                         f"aggregates, got {type(row).__name__}")
        activities = args.activity or sorted(COSTS)
        kappa = 1.0 if args.no_safety else args.safety_odds
        try:
            result = _assess_row(row, activities, model, safety_odds=kappa)
        except (InputContractError, DecisionContractError, ModelContractError) as exc:
            return _fail(str(exc))
        result.update({"place": args.place, "date": args.date,
                       "model_fingerprint": model_fingerprint(model)})
        if args.html:
            try:
                with open(args.html, "w", encoding="utf-8") as fh:
                    fh.write(html_sheet(args.place, args.date, result["probabilities"],
                                        result["decisions"], result["filled_inputs"],
                                        model_fingerprint=model_fingerprint(model)))
            except OSError as exc:
                return _fail(f"cannot write --html {args.html!r}: "
                             f"{exc.strerror or exc}")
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
        try:
            with open(args.input, newline="", encoding="utf-8") as fh:
                reader = csv.DictReader(fh)
                header = reader.fieldnames
                rows = list(reader)
        except OSError as exc:
            return _fail(f"cannot read input {args.input!r}: {exc.strerror or exc}")
        except (csv.Error, UnicodeDecodeError) as exc:
            return _fail(f"input {args.input!r} is not readable CSV: {exc}")
        # 0.5.0 input-door contract: 0.4.0 trusted the CSV shape -- a
        # typo'd or absent feature column silently became median fills
        # (batch never reported them), duplicate headers silently kept
        # the last column, extra/short row fields were ignored, and an
        # empty/header-only file exited 0 with a header-only output.
        if not header or all(not (h or "").strip() for h in header):
            return _fail("batch CSV has no header row")
        header = [h.strip() if isinstance(h, str) else h for h in header]
        duplicates = sorted({h for h in header if header.count(h) > 1})
        if duplicates:
            return _fail(f"batch CSV has duplicate column(s) {duplicates} "
                         f"(the last one would silently win)")
        unknown = [h for h in header
                   if h not in FEATURES and h not in ("place", "date")
                   and not (isinstance(h, str) and h.startswith("_"))]
        if unknown:
            return _fail(f"batch CSV has unknown column(s) {unknown} "
                         f"(typo? expected forecast aggregates or place/date)")
        if not rows:
            return _fail("batch CSV has a header but no data rows")
        out_rows = []
        for index, raw in enumerate(rows):
            line = index + 2  # CSV line number, header is line 1
            row = {(k.strip() if isinstance(k, str) else k): v
                   for k, v in raw.items()}
            if None in row:
                return _fail(f"row {line}: {len(row[None])} extra field(s) "
                             f"beyond the {len(header)}-column header")
            short = [k for k, v in row.items() if v is None]
            if short:
                return _fail(f"row {line}: missing field(s) for {short} "
                             f"(short row; use empty cells for missing values)")
            date = (row.get("date") or "").strip()
            if date and not _valid_date(date):
                return _fail(f"row {line}: date {date!r} is not a real "
                             f"YYYY-MM-DD date")
            clean = {}
            for k, v in row.items():
                if k in ("place", "date") or k.startswith("_"):
                    continue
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
                return _fail(f"row {line}: {exc}")
            d = result["decisions"][0]
            filled = result["filled_inputs"]
            out_rows.append({"place": _csv_safe(row.get("place", "") or ""),
                             "date": _csv_safe(date),
                             **{f"p_{c}": result["probabilities"][c] for c in CAUSES},
                             "action": d["action"], "conflict": d["conflict"],
                             "filled_count": len(filled),
                             "filled_inputs": ";".join(filled)})
        fieldnames = ["place", "date", "p_dust", "p_fog", "p_rain",
                      "action", "conflict", "filled_count", "filled_inputs"]
        try:
            fh = open(args.out, "w", newline="", encoding="utf-8") \
                if args.out else sys.stdout
            try:
                writer = csv.DictWriter(fh, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(out_rows)
            finally:
                if args.out:
                    fh.close()
        except OSError as exc:
            return _fail(f"cannot write --out {args.out!r}: "
                         f"{exc.strerror or exc}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
