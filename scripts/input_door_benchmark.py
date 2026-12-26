#!/usr/bin/env python3
"""Input-door benchmark (0.5.0 depth).

0.2.0 contracted aggregate values, 0.3.0 decision inputs, 0.4.0 the model
artifact -- but the input doors were trusted: a typo'd JSON key or CSV
column silently became a median fill, batch output never reported filled
inputs (a place/date-only CSV scored a confident ``normal`` day from
medians), duplicate headers kept the last column, extra/short row fields
were ignored, empty files exited 0, echoed place cells passed spreadsheet
formulas verbatim, ``--date`` was unvalidated, ``--safety-odds`` +
``--no-safety`` silently resolved to kappa=1, and unreadable inputs
tracebacked.

Legacy numbers below were measured live on unmodified 0.4.0 before the
fix (bars pre-registered in fajrgate-batch-work/preregistration.md) and
are recorded, not re-run.  The fixed column is verified here by running
the shipped CLI on the real Amman dust example.  Writes
docs/input-door.json.  Standard library only.
"""
import csv
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "src"))

# Measured live on unmodified 0.4.0, 2026-12-26 (real Amman dust example,
# clean p_dust 0.7786 / school remote_day).
LEGACY = {
    "batch_typo_header_rhmx": {"exit": 0, "p_fog": 0.0258,
                               "filled_reported": False},
    "batch_place_date_only": {"exit": 0, "p_dust": 0.0198,
                              "action": "normal", "filled_reported": False},
    "batch_duplicate_header": {"exit": 0, "kept": "last column"},
    "batch_extra_row_field": {"exit": 0},
    "batch_short_row": {"exit": 0},
    "batch_formula_place": {"exit": 0, "echoed_verbatim": True},
    "batch_header_only": {"exit": 0},
    "batch_empty_file": {"exit": 0},
    "assess_typo_key_rhmx": {"exit": 0, "unknown_named": False},
    "assess_garbage_date": {"exit": 0},
    "assess_safety_conflict": {"exit": 0, "kappa_used": 1.0},
    "assess_missing_file": {"exit": 1, "traceback": True},
    "assess_invalid_json": {"exit": 1, "traceback": True},
}


def run_cli(args):
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    r = subprocess.run([sys.executable, "-m", "fajrgate", *args],
                       capture_output=True, text=True, env=env)
    return r.returncode, r.stdout, r.stderr


def main() -> int:
    row = json.load(open(os.path.join(ROOT, "examples",
                                      "amman-dust-day.json"),
                         encoding="utf-8"))
    row.pop("_note", None)
    keys = list(row)
    vals = [row[k] for k in keys]
    fixed = {}
    with tempfile.TemporaryDirectory() as tmp:
        def write_csv(name, header, rows):
            path = os.path.join(tmp, name)
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(header)
                w.writerows(rows)
            return path

        def batch_case(name, path):
            rc, out, err = run_cli(["batch", "--input", path])
            fixed[name] = {"exit": rc,
                           "stderr": err.strip().removeprefix("fajrgate: "),
                           "stdout_first_data_row":
                               out.strip().splitlines()[1]
                               if rc == 0 and len(out.strip().splitlines()) > 1
                               else None}

        clean = write_csv("clean.csv", ["place", "date"] + keys,
                          [["Amman", "2025-04-30"] + vals])
        batch_case("batch_clean", clean)
        batch_case("batch_typo_header_rhmx", write_csv(
            "typo.csv",
            ["place", "date"] + ["rhmx" if k == "rhmax" else k
                                 for k in keys],
            [["Amman", "2025-04-30"] + vals]))
        batch_case("batch_place_date_only", write_csv(
            "only.csv", ["place", "date"], [["Amman", "2025-04-30"]]))
        batch_case("batch_duplicate_header", write_csv(
            "dup.csv", ["place", "date", "rhmax", "rhmax"],
            [["Amman", "2025-04-30", 71, 5]]))
        extra = os.path.join(tmp, "extra.csv")
        open(extra, "w", encoding="utf-8").write(
            "place,date,rhmax\nAmman,2025-04-30,71,EXTRA\n")
        batch_case("batch_extra_row_field", extra)
        short = os.path.join(tmp, "short.csv")
        open(short, "w", encoding="utf-8").write(
            "place,date,rhmax,rhmin\nAmman,2025-04-30,71\n")
        batch_case("batch_short_row", short)
        batch_case("batch_formula_place", write_csv(
            "formula.csv", ["place", "date", "rhmax"],
            [["=2+5+cmd|' /C calc'!A0", "2025-04-30", 71]]))
        batch_case("batch_header_only", write_csv(
            "headeronly.csv", ["place", "date", "rhmax"], []))
        empty = os.path.join(tmp, "empty.csv")
        open(empty, "w", encoding="utf-8").write("")
        batch_case("batch_empty_file", empty)

        typo = dict(row)
        typo["rhmx"] = typo.pop("rhmax")
        typo_path = os.path.join(tmp, "typo.json")
        json.dump(typo, open(typo_path, "w", encoding="utf-8"))
        clean_path = os.path.join(tmp, "clean.json")
        json.dump(row, open(clean_path, "w", encoding="utf-8"))
        bad_path = os.path.join(tmp, "bad.json")
        open(bad_path, "w", encoding="utf-8").write("{not json")
        for name, args in (
                ("assess_typo_key_rhmx",
                 ["assess", "--input", typo_path, "--json"]),
                ("assess_garbage_date",
                 ["assess", "--input", clean_path,
                  "--date", "next-tuesday"]),
                ("assess_safety_conflict",
                 ["assess", "--input", clean_path,
                  "--safety-odds", "5", "--no-safety", "--json"]),
                ("assess_missing_file",
                 ["assess", "--input", os.path.join(tmp, "nope.json")]),
                ("assess_invalid_json",
                 ["assess", "--input", bad_path]),
                ("assess_clean",
                 ["assess", "--input", clean_path, "--place", "Amman",
                  "--date", "2025-04-30", "--json"])):
            rc, out, err = run_cli(args)
            fixed[name] = {"exit": rc,
                           "stderr": err.strip().removeprefix("fajrgate: ")}
            if name == "assess_clean" and rc == 0:
                fixed[name]["probabilities"] = \
                    json.loads(out)["probabilities"]

    refused = [k for k, v in fixed.items()
               if k not in ("batch_clean", "batch_place_date_only",
                            "batch_formula_place", "assess_clean")
               and v["exit"] == 3]
    report = {
        "benchmark": "input-door contract (0.5.0)",
        "example": "examples/amman-dust-day.json (real ERA5 aggregates, "
                   "METAR dust day; clean p_dust 0.7786, school remote_day)",
        "legacy_0_4_0_measured_live_before_fix": LEGACY,
        "fixed_0_5_0_verified_by_this_script": fixed,
        "refused_by_name_exit_3": sorted(refused),
        "declared_residuals": [
            "A place/date-only batch row still scores from medians by "
            "design (missing-fill path), but the output now carries "
            "filled_count=40 and the full filled_inputs list, so it can "
            "no longer masquerade as a measured day.",
            "Underscore-prefixed metadata keys/columns and place/date "
            "are allowed and ignored by scoring.",
            "Headline LOSO metrics unchanged, not re-run; model artifact "
            "unchanged.",
        ],
    }
    out_path = os.path.join(ROOT, "docs", "input-door.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print(f"legacy place/date-only: p_dust "
          f"{LEGACY['batch_place_date_only']['p_dust']} action normal, "
          f"filled not reported")
    print(f"fixed refused by name (exit 3): {len(refused)}/11 door cases")
    print(f"fixed clean batch row: "
          f"{fixed['batch_clean']['stdout_first_data_row']}")
    print(f"fixed place/date-only row: "
          f"{fixed['batch_place_date_only']['stdout_first_data_row'][:110]}...")
    print("wrote docs/input-door.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
