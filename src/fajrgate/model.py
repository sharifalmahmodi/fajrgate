"""Zero-dependency inference for the exported FajrGate model.

The model is three gradient-boosted-stump heads (dust / fog / rain),
implemented from scratch in scripts/train.py and exported as auditable
JSON: every stump is {feature, threshold, left, right}.  Platt calibration
parameters travel with each head.
"""
from __future__ import annotations

import hashlib
import json
import math
import os

from .features import CAUSES, FEATURES, InputContractError, derive, validate_row

_MODEL_PATH = os.path.join(os.path.dirname(__file__), "data", "model.json")
_cache: dict | None = None


def load_model(path: str | None = None) -> dict:
    global _cache
    if path is None and _cache is not None:
        return _cache
    with open(path or _MODEL_PATH, encoding="utf-8") as fh:
        model = json.load(fh)
    if model.get("features") != FEATURES:
        raise ValueError("model.json feature list does not match fajrgate.features.FEATURES")
    if path is None:
        _cache = model
    return model


def model_fingerprint(model: dict) -> str:
    blob = json.dumps(model, sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def _sigmoid(z: float) -> float:
    if z < -35:
        return 0.0
    if z > 35:
        return 1.0
    return 1.0 / (1.0 + math.exp(-z))


def predict_causes(row: dict, model: dict | None = None,
                   validate: bool = True) -> tuple[dict, list[str]]:
    """Return ({cause: probability}, [features filled from medians]).

    Physically impossible aggregates raise InputContractError naming the
    fields (0.2.0 input contract; ``validate=False`` reproduces the 0.1.0
    silent behaviour for the benchmark only).  Missing/NaN fields are
    still filled from medians and reported.
    """
    if validate:
        problems = validate_row(row)
        if problems:
            raise InputContractError(
                "impossible forecast aggregates: " + "; ".join(problems))
    model = model or load_model()
    phys = model.get("physics", {})
    full = derive(row, u0=phys.get("u0", 9.0), beta=phys.get("beta", 0.055))
    medians = model["medians"]
    filled: list[str] = []
    values: dict[str, float] = {}
    for name in FEATURES:
        v = full.get(name)
        if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
            values[name] = float(medians[name])
            filled.append(name)
        else:
            values[name] = float(v)
    probs: dict[str, float] = {}
    for cause in CAUSES:
        head = model["heads"][cause]
        score = float(head["init"])
        for stump in head["stumps"]:
            score += stump["left"] if values[stump["feature"]] <= stump["threshold"] else stump["right"]
        platt = head["platt"]
        probs[cause] = _sigmoid(platt["a"] * score + platt["b"])
    return probs, filled
