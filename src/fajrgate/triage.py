"""MAFRAQ triage — the original algorithm in FajrGate.

MAFRAQ (Arabic مفرق, "crossroads" - where the right route diverges by cause): cause-conditional action routing with
asymmetric safety inflation.

Problem it solves that single-hazard gates do not: tomorrow's visibility may
collapse for *different causes that demand opposite actions*.  A dust day
wants children kept indoors all day; a fog morning wants a two-hour delay
and then a normal day; a rain day wants wadis and underpasses avoided.
Thresholding one visibility probability cannot express that.  MAFRAQ takes
cause probabilities (dust/fog/rain), an activity cost matrix declared by
the decision owner, and a safety inflation ``kappa`` for the health-critical
cause (dust), and returns the minimum-expected-cost action plus a conflict
flag when two causes are close enough that a human should look again at dawn.

Formulation
-----------
States s in {dust, fog, rain, clear} with probabilities from the model heads
(p_clear = max(0, 1 - p_dust - p_fog - p_rain), renormalised).  For activity
A with actions a and declared costs C_A[a][s], MAFRAQ chooses

    a* = argmin_a  sum_s  q_s * C_A[a][s]

where the dust probability first passes a safety inflation in *odds*
space, q_dust = kappa * p / (kappa * p + 1 - p), and the other q are
rescaled to sum to 1.  Odds inflation (kappa >= 1) was measured against
the obvious additive inflation (p + delta) on held-out stations: at the
same missed-dust tolerance it realised lower cost in every activity in
both calibration directions, because it barely moves near-zero dust
probabilities on clear days while strongly lifting uncertain ones
(docs/algorithms.md).  ``kappa`` is calibrated on held-out stations
(scripts/train.py) so that the fraction of real dust days on which
MAFRAQ still chooses the unprotected action stays below a declared
tolerance, at minimum added alert burden.  kappa = 1 is the pure
cost-optimal mode.  Complexity is O(|actions| * |states|) per decision.

Costs are *declared policy*, not learned: defaults below are documented
starting points a ministry/employer replaces with its own values.  The
backtest in docs/benchmarks.md reports realised cost under these defaults
and sensitivity to the dust-miss cost.
"""
from __future__ import annotations

import math

STATES = ("dust", "fog", "rain", "clear")
CAUSES = ("dust", "fog", "rain")


class DecisionContractError(ValueError):
    """Raised when MAFRAQ decision inputs are impossible or ambiguous.

    0.2.0 contracted the forecast aggregates but not the decision layer:
    a missing/typo'd cause defaulted to 0 (empty probs = confident clear
    day), percent-scale probabilities were clamped to equal thirds, NaN
    dust became 1.0, kappa=NaN/negative silently switched the safety
    inflation off, and NaN costs made the unprotected action win.  All
    of those now fail loudly with the field named
    (docs/decision-contract.json).  Nothing is reinterpreted or
    defaulted: percent-scale input is refused, not rescaled.
    """

# action -> state -> cost (arbitrary declared units; ratios matter)
COSTS: dict[str, dict[str, dict[str, float]]] = {
    "school": {
        "normal":     {"dust": 10.0, "fog": 6.0, "rain": 5.0, "clear": 0.0},
        "delay_2h":   {"dust": 8.0,  "fog": 1.0, "rain": 3.0, "clear": 1.0},
        "remote_day": {"dust": 1.0,  "fog": 3.0, "rain": 2.0, "clear": 3.0},
    },
    "road": {
        "normal":       {"dust": 8.0, "fog": 10.0, "rain": 6.0, "clear": 0.0},
        "slow_convoy":  {"dust": 3.0, "fog": 3.0,  "rain": 3.0, "clear": 1.5},
        "hold_travel":  {"dust": 1.0, "fog": 1.0,  "rain": 1.0, "clear": 4.0},
    },
    "outdoor_work": {
        "normal":        {"dust": 10.0, "fog": 2.0, "rain": 4.0, "clear": 0.0},
        "respirators":   {"dust": 3.0,  "fog": 2.0, "rain": 4.0, "clear": 1.0},
        "stop_outdoor":  {"dust": 1.0,  "fog": 3.0, "rain": 1.0, "clear": 4.0},
    },
}

ACTION_LABELS = {
    "normal": ("Normal day", "يوم عادي"),
    "delay_2h": ("Delay start 2 hours, re-check at dawn", "تأخير البدء ساعتين وإعادة الفحص عند الفجر"),
    "remote_day": ("Remote / stay-home day", "يوم عن بُعد / البقاء في المنزل"),
    "slow_convoy": ("Slow convoy, lights on, no overtaking", "قافلة بطيئة، أنوار مشغّلة، دون تجاوز"),
    "hold_travel": ("Hold non-essential travel", "إيقاف السفر غير الضروري"),
    "respirators": ("Respirators + rotate outdoor crews", "كمامات تنفس وتدوير فرق العمل الخارجي"),
    "stop_outdoor": ("Stop outdoor work", "إيقاف العمل الخارجي"),
}

CAUSE_LABELS = {
    "dust": ("Dust / sand", "غبار / رمال"),
    "fog": ("Fog / mist", "ضباب"),
    "rain": ("Rain low-visibility", "مطر منخفض الرؤية"),
    "clear": ("No low-visibility cause", "لا سبب لانخفاض الرؤية"),
}


def _finite_number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    fv = float(value)
    return fv if math.isfinite(fv) else None


def _decision_problems(probs, delta_dust, safety_odds) -> list[str]:
    problems: list[str] = []
    if not isinstance(probs, dict):
        return [f"probs must be a dict of cause probabilities, "
                f"got {type(probs).__name__}"]
    for key in probs:
        if key not in CAUSES:
            problems.append(f"unknown cause {key!r} (expected {CAUSES})")
    for cause in CAUSES:
        if cause not in probs:
            problems.append(f"missing cause probability {cause!r} "
                            f"(never defaulted to 0)")
            continue
        fv = _finite_number(probs[cause])
        if fv is None:
            problems.append(f"p_{cause}={probs[cause]!r} is not a finite number")
        elif not 0.0 <= fv <= 1.0:
            problems.append(f"p_{cause}={fv} outside [0, 1] "
                            f"(percent-scale input is refused, not rescaled)")
    kappa = _finite_number(safety_odds)
    if kappa is None:
        problems.append(f"safety_odds={safety_odds!r} is not a finite number")
    elif kappa < 1.0:
        problems.append(f"safety_odds={kappa} < 1 (kappa=1 is the explicit "
                        f"cost-optimal mode; below 1 would deflate dust odds)")
    delta = _finite_number(delta_dust)
    if delta is None or not 0.0 <= delta <= 1.0:
        problems.append(f"delta_dust={delta_dust!r} outside [0, 1]")
    return problems


def _check_decision(probs, delta_dust, safety_odds) -> None:
    problems = _decision_problems(probs, delta_dust, safety_odds)
    if problems:
        raise DecisionContractError(
            "impossible decision inputs: " + "; ".join(problems))


def state_probabilities(probs: dict, delta_dust: float = 0.0,
                        safety_odds: float = 1.0,
                        validate: bool = True) -> dict:
    """Convert cause-head probabilities to a state distribution with the
    MAFRAQ safety inflation applied to dust.

    ``safety_odds`` (kappa) multiplies the dust odds; ``delta_dust`` is the
    legacy additive form, kept for comparison/ablation only.  Impossible
    decision inputs raise DecisionContractError (0.3.0 decision contract;
    ``validate=False`` reproduces the 0.2.0 silent clamping/defaulting
    for the benchmark only).
    """
    if validate:
        _check_decision(probs, delta_dust, safety_odds)
    p = {c: min(max(float(probs.get(c, 0.0)), 0.0), 1.0) for c in ("dust", "fog", "rain")}
    kappa = max(float(safety_odds), 1.0)
    if kappa > 1.0 and p["dust"] < 1.0:
        p["dust"] = kappa * p["dust"] / (kappa * p["dust"] + 1.0 - p["dust"])
    p["dust"] = min(1.0, p["dust"] + max(delta_dust, 0.0))
    total = sum(p.values())
    if total > 1.0:
        p = {k: v / total for k, v in p.items()}
        p["clear"] = 0.0
    else:
        p["clear"] = 1.0 - total
    return p


def _matrix_problems(activity, costs) -> list[str]:
    table = COSTS if costs is None else costs
    if not isinstance(table, dict) or activity not in table:
        known = sorted(table) if isinstance(table, dict) else []
        return [f"unknown activity {activity!r} (known: {known})"]
    matrix = table[activity]
    if not isinstance(matrix, dict) or not matrix:
        return [f"cost matrix for {activity!r} has no actions"]
    problems: list[str] = []
    for action, row in matrix.items():
        if action not in ACTION_LABELS:
            problems.append(f"unknown action {action!r} in cost matrix")
            continue
        if not isinstance(row, dict):
            problems.append(f"costs[{action!r}] is not a dict of state costs")
            continue
        for state in row:
            if state not in STATES:
                problems.append(f"unknown state {state!r} in costs[{action!r}]")
        for state in STATES:
            if state not in row:
                problems.append(f"costs[{action!r}] missing state {state!r}")
                continue
            fv = _finite_number(row[state])
            if fv is None or fv < 0.0:
                problems.append(
                    f"costs[{action!r}][{state!r}]={row[state]!r} "
                    f"is not a finite cost >= 0")
    return problems


def mafraq_decide(probs: dict, activity: str = "school", delta_dust: float = 0.0,
                costs: dict | None = None, conflict_margin: float = 0.08,
                safety_odds: float = 1.0, validate: bool = True) -> dict:
    """Choose the minimum-expected-cost action for one activity.

    Returns action, expected costs per action, state probabilities, the
    dominant cause, and a conflict flag (top two causes within
    ``conflict_margin``) meaning: re-check observations at dawn before
    committing to an irreversible action.  Impossible decision inputs
    (missing/typo'd/percent-scale/NaN probabilities, kappa < 1 or
    non-finite, unknown activity/action, incomplete or NaN cost matrix,
    conflict margin outside [0, 1]) raise DecisionContractError naming
    the fields; ``validate=False`` reproduces 0.2.0 for the benchmark.
    """
    if validate:
        problems = _decision_problems(probs, delta_dust, safety_odds)
        problems += _matrix_problems(activity, costs)
        margin = _finite_number(conflict_margin)
        if margin is None or not 0.0 <= margin <= 1.0:
            problems.append(f"conflict_margin={conflict_margin!r} outside [0, 1]")
        if problems:
            raise DecisionContractError(
                "impossible decision inputs: " + "; ".join(problems))
    matrix = (costs or COSTS)[activity]
    q = state_probabilities(probs, delta_dust=delta_dust,
                            safety_odds=safety_odds, validate=validate)
    expected = {a: sum(q[s] * c[s] for s in STATES) for a, c in matrix.items()}
    action = min(expected, key=lambda a: (expected[a], a))
    ranked = sorted(((q[c], c) for c in ("dust", "fog", "rain")), reverse=True)
    conflict = ranked[0][0] > 0.15 and (ranked[0][0] - ranked[1][0]) < conflict_margin
    return {
        "activity": activity,
        "action": action,
        "action_label_en": ACTION_LABELS[action][0],
        "action_label_ar": ACTION_LABELS[action][1],
        "expected_costs": {a: round(v, 4) for a, v in expected.items()},
        "state_probabilities": {s: round(q[s], 4) for s in STATES},
        "dominant_cause": ranked[0][1] if ranked[0][0] >= 0.15 else "clear",
        "conflict": bool(conflict),
        "delta_dust": delta_dust,
        "safety_odds": safety_odds,
    }


def realised_cost(action: str, activity: str, true_states: dict,
                  costs: dict | None = None) -> float:
    """Cost of an action on a realised day.  Multi-cause days charge the
    worst realised cause (a day can be both dusty and foggy); clear days
    charge the clear column."""
    problems = _matrix_problems(activity, costs)
    table = COSTS if costs is None else costs
    if not problems and action not in table[activity]:
        problems.append(f"unknown action {action!r} for activity {activity!r}")
    if problems:
        raise DecisionContractError(
            "impossible decision inputs: " + "; ".join(problems))
    matrix = table[activity]
    realised = [s for s in ("dust", "fog", "rain") if true_states.get(s)]
    if not realised:
        return matrix[action]["clear"]
    return max(matrix[action][s] for s in realised)
