import json
import math
import os

import pytest

from fajrgate.features import (FEATURES, InputContractError,
                               adapted_threshold_ms, derive,
                               emission_flux, fog_saturation_index,
                               sector_dryness_memory)
from fajrgate.model import load_model, model_fingerprint, predict_causes
from fajrgate.report import html_sheet, text_sheet
from fajrgate.triage import COSTS, mafraq_decide, realised_cost, state_probabilities

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")


def load_example(name):
    with open(os.path.join(EXAMPLES, name)) as fh:
        return json.load(fh)


# ---- physics -------------------------------------------------------------
def test_emission_flux_zero_below_threshold():
    assert emission_flux(10.0, 7.0) == 0.0  # 10 km/h = 2.8 m/s < 7


def test_emission_flux_increases_with_gust():
    vals = [emission_flux(g, 7.0) for g in (30, 50, 70, 90)]
    assert vals == sorted(vals) and vals[-1] > 0


def test_adapted_threshold_rises_with_humidity_and_floors():
    # moist crust binds loose material: same gust emits less dust
    assert adapted_threshold_ms(5) < adapted_threshold_ms(30) < adapted_threshold_ms(70)
    assert adapted_threshold_ms(-50) >= 3.5


def test_fog_index_high_when_saturated_calm_clear():
    hi = fog_saturation_index(0.2, 98, 3, 0)
    lo = fog_saturation_index(12, 30, 60, 90)
    assert hi > 0.7 and lo < 0.05


def test_sector_memory_alignment_matters():
    dry_days = [{"et0": 6, "precip": 0, "gust_dir": 270} for _ in range(14)]
    dm, sdm_same = sector_dryness_memory(dry_days, 270)
    _, sdm_opp = sector_dryness_memory(dry_days, 90)
    assert dm > 0 and sdm_same > sdm_opp
    assert sdm_same == pytest.approx(dm)  # perfect alignment


def test_sector_memory_rain_cancels_dryness():
    wet = [{"et0": 2, "precip": 9, "gust_dir": 270} for _ in range(14)]
    assert sector_dryness_memory(wet, 270) == (0.0, 0.0)


def test_derive_adds_physics_features():
    row = derive({"gust_max": 80, "rhmin": 8,
                  "spread_min": 1, "rhmax": 90, "wind_max": 10, "cloud_mean": 10})
    assert row["emission_flux_adapted"] > 0
    assert 0 <= row["fog_saturation_index"] <= 1


# ---- MAFRAQ triage ----------------------------------------------------------
def test_state_probabilities_sum_to_one():
    q = state_probabilities({"dust": 0.5, "fog": 0.4, "rain": 0.3}, delta_dust=0.1)
    assert sum(q.values()) == pytest.approx(1.0)
    q2 = state_probabilities({"dust": 0.1, "fog": 0.05, "rain": 0.0})
    assert q2["clear"] == pytest.approx(0.85)


def test_mafraq_dust_school_remote_fog_school_delay():
    dust = mafraq_decide({"dust": 0.8, "fog": 0.02, "rain": 0.0}, "school")
    fog = mafraq_decide({"dust": 0.02, "fog": 0.8, "rain": 0.0}, "school")
    assert dust["action"] == "remote_day"
    assert fog["action"] == "delay_2h"


def test_mafraq_clear_day_is_normal_everywhere():
    for activity in COSTS:
        d = mafraq_decide({"dust": 0.01, "fog": 0.01, "rain": 0.0}, activity)
        assert d["action"] == "normal" and d["dominant_cause"] == "clear"


def test_mafraq_delta_never_makes_dust_action_less_protective():
    order = {"normal": 0, "delay_2h": 1, "remote_day": 2}
    probs = {"dust": 0.22, "fog": 0.05, "rain": 0.02}
    a0 = mafraq_decide(probs, "school", delta_dust=0.0)["action"]
    a1 = mafraq_decide(probs, "school", delta_dust=0.3)["action"]
    assert order[a1] >= order[a0]


def test_mafraq_conflict_flag_on_close_causes():
    d = mafraq_decide({"dust": 0.40, "fog": 0.36, "rain": 0.0}, "school")
    assert d["conflict"] is True
    d2 = mafraq_decide({"dust": 0.70, "fog": 0.05, "rain": 0.0}, "school")
    assert d2["conflict"] is False


def test_realised_cost_charges_worst_realised_cause():
    assert realised_cost("normal", "school", {"dust": 1, "fog": 1, "rain": 0}) == 10.0
    assert realised_cost("remote_day", "school", {"dust": 0, "fog": 0, "rain": 0}) == 3.0


def test_mafraq_expected_costs_cover_all_actions():
    d = mafraq_decide({"dust": 0.3, "fog": 0.3, "rain": 0.1}, "road")
    assert set(d["expected_costs"]) == set(COSTS["road"])


# ---- model / examples -----------------------------------------------------
def test_model_loads_and_fingerprint_stable():
    m = load_model()
    assert m["features"] == FEATURES
    assert model_fingerprint(m) == model_fingerprint(load_model())
    assert set(m["heads"]) == {"dust", "fog", "rain"}


@pytest.mark.parametrize("name", ["amman-dust-day.json", "amman-fog-day.json",
                                  "tunis-clear-day.json", "casablanca-rain-day.json"])
def test_examples_predict_valid_probabilities(name):
    probs, filled = predict_causes(load_example(name))
    assert set(probs) == {"dust", "fog", "rain"}
    assert all(0.0 <= p <= 1.0 for p in probs.values())
    assert filled == []


def test_dust_example_scores_dust_above_clear_example():
    dust, _ = predict_causes(load_example("amman-dust-day.json"))
    clear, _ = predict_causes(load_example("tunis-clear-day.json"))
    assert dust["dust"] > clear["dust"]


def test_fog_example_scores_fog_above_clear_example():
    fog, _ = predict_causes(load_example("amman-fog-day.json"))
    clear, _ = predict_causes(load_example("tunis-clear-day.json"))
    assert fog["fog"] > clear["fog"]


def test_missing_inputs_filled_and_reported():
    probs, filled = predict_causes({"gust_max": 60})
    assert len(filled) > 20
    assert all(0.0 <= p <= 1.0 for p in probs.values())


def test_nan_input_is_filled_not_propagated():
    row = load_example("tunis-clear-day.json")
    row["gust_max"] = float("nan")
    probs, filled = predict_causes(row)
    assert "gust_max" in filled
    assert all(math.isfinite(p) for p in probs.values())


# ---- report ---------------------------------------------------------------
def test_text_sheet_bilingual_with_disclaimer():
    probs = {"dust": 0.7, "fog": 0.05, "rain": 0.01}
    decisions = [mafraq_decide(probs, a) for a in ("school", "road", "outdoor_work")]
    txt = text_sheet("Amman", "2025-04-30", probs, decisions)
    assert "70%" in txt and "غبار" in txt and "not an official warning" in txt


def test_html_sheet_is_rtl_and_escapes_place():
    probs = {"dust": 0.1, "fog": 0.6, "rain": 0.0}
    decisions = [mafraq_decide(probs, "school")]
    page = html_sheet("<script>x</script>", "2025-01-01", probs, decisions)
    assert 'dir="rtl"' in page and "<script>x" not in page


def test_mafraq_safety_odds_monotone_and_clear_day_stays_normal():
    order = {"normal": 0, "delay_2h": 1, "remote_day": 2}
    probs = {"dust": 0.10, "fog": 0.05, "rain": 0.0}
    a0 = mafraq_decide(probs, "school")["action"]
    a1 = mafraq_decide(probs, "school", safety_odds=5.2)["action"]
    assert order[a1] >= order[a0]
    # odds inflation barely moves near-zero dust probability (unlike additive)
    q = state_probabilities({"dust": 0.001, "fog": 0.0, "rain": 0.0}, safety_odds=5.2)
    assert q["dust"] < 0.01
    clear = mafraq_decide({"dust": 0.001, "fog": 0.01, "rain": 0.0},
                          "school", safety_odds=5.2)
    assert clear["action"] == "normal"


# ---- input contract (0.2.0) -------------------------------------------------
def test_zero_is_a_real_value_not_missing():
    calm = derive({"spread_min": 0.2, "rhmax": 98, "wind_max": 0,
                   "cloud_mean": 0})
    assert calm["fog_saturation_index"] == pytest.approx(
        fog_saturation_index(0.2, 98, 0, 0))
    dry = derive({"spread_min": 0.2, "rhmax": 0, "wind_max": 10,
                  "cloud_mean": 0})
    assert dry["fog_saturation_index"] == 0.0
    # gust_dir=0 is north: aligned memory must exceed opposite-sector
    north = [{"et0": 6, "precip": 0, "gust_dir": 0} for _ in range(14)]
    _, sdm_same = sector_dryness_memory(north, 0)
    _, sdm_opp = sector_dryness_memory(north, 180)
    assert sdm_same > sdm_opp


def test_swapped_fields_are_refused_with_names():
    from fajrgate.features import InputContractError, validate_row
    row = load_example("amman-fog-day.json")
    row["rhmax"], row["rhmin"] = row["rhmin"], row["rhmax"]
    problems = validate_row(row)
    assert any("rhmin" in p and "rhmax" in p for p in problems)
    with pytest.raises(InputContractError):
        predict_causes(row)
    # validate=False reproduces the 0.1.0 silent behaviour (benchmark only)
    probs, _ = predict_causes(row, validate=False)
    assert all(0.0 <= p <= 1.0 for p in probs.values())


def test_impossible_ranges_and_windows_refused():
    from fajrgate.features import validate_row
    base = load_example("tunis-clear-day.json")
    for mutate in (
            lambda r: r.update(rhmax=140),
            lambda r: r.update(lat=91),
            lambda r: r.update(precip_3d=r["precip_30d"] + 50),
            lambda r: r.update(wind_mean=r["wind_max"] + 30),
            lambda r: r.update(doy_sin=2.0),
            lambda r: r.update(prev_dust=0.5),
            lambda r: r.update(gust_max="storm"),
    ):
        row = dict(base)
        mutate(row)
        assert validate_row(row), row


def test_examples_and_missing_still_pass_contract():
    from fajrgate.features import validate_row
    for name in ("amman-dust-day.json", "amman-fog-day.json",
                 "tunis-clear-day.json", "casablanca-rain-day.json"):
        assert validate_row(load_example(name)) == []
    assert validate_row({}) == []          # missing -> median fill
    assert validate_row({"gust_max": float("nan")}) == []


# ---- decision contract (0.3.0) ----------------------------------------------
def test_missing_or_typo_cause_never_defaults_to_clear():
    from fajrgate.triage import DecisionContractError
    for bad in ({}, {"fog": 0.9, "rain": 0.0},
                {"dustt": 0.9, "fog": 0.0, "rain": 0.0},
                {"dust": 0.1, "fog": 0.0, "rain": 0.0, "clear": 0.9}):
        with pytest.raises(DecisionContractError):
            mafraq_decide(bad, "school")
    # validate=False reproduces the 0.2.0 silent clear day (benchmark only)
    assert mafraq_decide({}, "school", validate=False)["action"] == "normal"


def test_percent_nan_and_out_of_range_probs_refused():
    from fajrgate.triage import DecisionContractError
    base = {"dust": 0.2, "fog": 0.05, "rain": 0.02}
    for bad in ({"dust": 68, "fog": 2, "rain": 8},
                {**base, "dust": float("nan")},
                {**base, "fog": float("inf")},
                {**base, "dust": -0.5},
                {**base, "dust": True},
                {**base, "dust": "0.9"}):
        with pytest.raises(DecisionContractError):
            mafraq_decide(bad, "school")


def test_kappa_delta_and_margin_contract():
    from fajrgate.triage import DecisionContractError
    base = {"dust": 0.2, "fog": 0.05, "rain": 0.02}
    for kw in ({"safety_odds": float("nan")}, {"safety_odds": -5},
               {"safety_odds": 0.5}, {"safety_odds": float("inf")},
               {"delta_dust": float("nan")}, {"delta_dust": -0.2},
               {"delta_dust": 1.5}, {"conflict_margin": float("nan")},
               {"conflict_margin": -0.1}):
        with pytest.raises(DecisionContractError):
            mafraq_decide(base, "school", **kw)
    # kappa=1 stays the explicit cost-optimal mode
    assert mafraq_decide(base, "school", safety_odds=1.0)["action"]


def test_activity_and_cost_matrix_contract():
    from fajrgate.triage import DecisionContractError
    base = {"dust": 0.9, "fog": 0.0, "rain": 0.0}
    with pytest.raises(DecisionContractError):
        mafraq_decide(base, "hospital")
    nan_costs = {"school": {
        "normal": {"dust": float("nan"), "fog": 0, "rain": 0, "clear": 0},
        "remote_day": {"dust": 1, "fog": 3, "rain": 2, "clear": 3}}}
    with pytest.raises(DecisionContractError):
        mafraq_decide(base, "school", costs=nan_costs)
    # 0.2.0 chose the unprotected action here (NaN expected cost won)
    legacy = mafraq_decide(base, "school", costs=nan_costs, validate=False)
    assert legacy["action"] == "normal"
    with pytest.raises(DecisionContractError):
        mafraq_decide(base, "school",
                      costs={"school": {"normal": {"dust": 10}}})
    with pytest.raises(DecisionContractError):
        realised_cost("close_everything", "school", {"dust": 1})


def test_cli_decision_contract_exit_codes(tmp_path):
    from fajrgate.cli import main
    example = os.path.join(EXAMPLES, "amman-dust-day.json")
    # typo'd gate name: refused (3), never a silent pass; correct name: 2
    assert main(["assess", "--input", example, "--activity", "school",
                 "--fail-on-action", "remote-dya"]) == 3
    assert main(["assess", "--input", example, "--activity", "school",
                 "--fail-on-action", "remote_day"]) == 2
    assert main(["assess", "--input", example,
                 "--safety-odds", "nan"]) == 3
    assert main(["assess", "--input", example,
                 "--safety-odds", "-5"]) == 3
    bad = tmp_path / "list.json"
    bad.write_text("[1, 2]", encoding="utf-8")
    assert main(["assess", "--input", str(bad)]) == 3


# ---- artifact integrity (0.4.0) ---------------------------------------------
def test_shipped_artifact_validates_and_checksum_matches():
    from fajrgate.model import artifact_sha256, validate_model
    m = load_model()
    assert validate_model(m) is m
    assert m["sha256"] == artifact_sha256(m)


def test_artifact_mutations_refused_by_name():
    import copy
    from fajrgate.model import ModelContractError, validate_model
    base = load_model()
    for mutate in (
            lambda x: x["heads"]["dust"]["platt"].update(a=-1),
            lambda x: x["heads"]["dust"].update(stumps=[]),
            lambda x: x["medians"].update(rhmax=float("nan")),
            lambda x: x["mafraq"].update(safety_odds=0.5),
            lambda x: x.update(backdoor=True),
            lambda x: x["heads"]["dust"].update(init=-20),  # schema-valid, checksum
    ):
        bad = copy.deepcopy(base)
        mutate(bad)
        with pytest.raises(ModelContractError):
            validate_model(bad)
        with pytest.raises(ModelContractError):
            predict_causes({"gust_max": 60}, bad)


def test_sheet_carries_fingerprint_and_validity():
    probs = {"dust": 0.8, "fog": 0.02, "rain": 0.06}
    decisions = [mafraq_decide(probs, "school")]
    txt = text_sheet("Amman", "2025-04-30", probs, decisions,
                     model_fingerprint="abc123")
    assert "Valid for: 2025-04-30" in txt and "abc123" in txt
    undated = text_sheet("Amman", "", probs, decisions,
                         model_fingerprint="abc123")
    assert "date not supplied" in undated
    page = html_sheet("Amman", "2025-04-30", probs, decisions,
                      model_fingerprint="abc123")
    assert "Valid for: 2025-04-30" in page and "abc123" in page


# ---- input-door contract (0.5.0) --------------------------------------------
def test_unknown_field_refused_metadata_allowed():
    with pytest.raises(InputContractError, match="rhmx"):
        predict_causes({"rhmx": 71})
    probs, filled = predict_causes(
        {"rhmax": 71, "_note": "meta", "place": "Amman",
         "date": "2025-04-30"})
    assert "rhmax" not in filled


def test_batch_door_contract(tmp_path, capsys):
    from fajrgate.cli import main
    typo = tmp_path / "typo.csv"
    typo.write_text("place,date,rhmx\nAmman,2025-04-30,71\n",
                    encoding="utf-8")
    assert main(["batch", "--input", str(typo)]) == 3
    dup = tmp_path / "dup.csv"
    dup.write_text("place,date,rhmax,rhmax\nAmman,2025-04-30,71,5\n",
                   encoding="utf-8")
    assert main(["batch", "--input", str(dup)]) == 3
    extra = tmp_path / "extra.csv"
    extra.write_text("place,date,rhmax\nAmman,2025-04-30,71,X\n",
                     encoding="utf-8")
    assert main(["batch", "--input", str(extra)]) == 3
    short = tmp_path / "short.csv"
    short.write_text("place,date,rhmax,rhmin\nAmman,2025-04-30,71\n",
                     encoding="utf-8")
    assert main(["batch", "--input", str(short)]) == 3
    empty = tmp_path / "empty.csv"
    empty.write_text("", encoding="utf-8")
    assert main(["batch", "--input", str(empty)]) == 3
    header_only = tmp_path / "header.csv"
    header_only.write_text("place,date,rhmax\n", encoding="utf-8")
    assert main(["batch", "--input", str(header_only)]) == 3
    assert main(["batch", "--input", str(tmp_path / "nope.csv")]) == 3
    capsys.readouterr()


def test_batch_reports_filled_and_neutralises_formula(tmp_path, capsys):
    from fajrgate.cli import main
    only = tmp_path / "only.csv"
    only.write_text("place,date\n=2+5,2025-04-30\n", encoding="utf-8")
    assert main(["batch", "--input", str(only)]) == 0
    out = capsys.readouterr().out
    assert "filled_count,filled_inputs" in out
    assert "'=2+5" in out and ",40," in out


def test_assess_door_contract(tmp_path):
    from fajrgate.cli import main
    example = os.path.join(EXAMPLES, "amman-dust-day.json")
    assert main(["assess", "--input", example,
                 "--date", "next-tuesday"]) == 3
    assert main(["assess", "--input", example, "--date", "2025-02-30"]) == 3
    assert main(["assess", "--input", example, "--safety-odds", "5",
                 "--no-safety"]) == 3
    assert main(["assess", "--input", str(tmp_path / "nope.json")]) == 3
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert main(["assess", "--input", str(bad)]) == 3
    assert main(["assess", "--input", example, "--place", "Amman",
                 "--date", "2025-04-30"]) == 0
