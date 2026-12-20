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

STATES = ("dust", "fog", "rain", "clear")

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


def state_probabilities(probs: dict, delta_dust: float = 0.0,
                        safety_odds: float = 1.0) -> dict:
    """Convert cause-head probabilities to a state distribution with the
    MAFRAQ safety inflation applied to dust.

    ``safety_odds`` (kappa) multiplies the dust odds; ``delta_dust`` is the
    legacy additive form, kept for comparison/ablation only.
    """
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


def mafraq_decide(probs: dict, activity: str = "school", delta_dust: float = 0.0,
                costs: dict | None = None, conflict_margin: float = 0.08,
                safety_odds: float = 1.0) -> dict:
    """Choose the minimum-expected-cost action for one activity.

    Returns action, expected costs per action, state probabilities, the
    dominant cause, and a conflict flag (top two causes within
    ``conflict_margin``) meaning: re-check observations at dawn before
    committing to an irreversible action.
    """
    matrix = (costs or COSTS)[activity]
    q = state_probabilities(probs, delta_dust=delta_dust, safety_odds=safety_odds)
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
    matrix = (costs or COSTS)[activity]
    realised = [s for s in ("dust", "fog", "rain") if true_states.get(s)]
    if not realised:
        return matrix[action]["clear"]
    return max(matrix[action][s] for s in realised)
