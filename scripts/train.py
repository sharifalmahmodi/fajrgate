#!/usr/bin/env python3
"""Train and evaluate FajrGate from fetched raw data (numpy only).

Evaluation protocol (all numbers in README/docs come from this script):
- Leave-one-station-out (LOSO) over 27 Arab/North-Africa stations:
  gradient-boosted stumps (from scratch) vs logistic regression (from
  scratch) vs climatology / persistence / physics-index baselines.
- Adapted known algorithm: Gillette/Marticorena-Bergametti threshold
  emission flux, fixed threshold vs sector-dryness-memory-modulated
  threshold (parameters grid-fitted on training stations only, per fold).
- Temporal holdout (train <=2022, test 2023-2025).
- Grouped station-fold ablations (sector memory / antecedent / persistence
  / physics features).
- MAFRAQ policy backtest on LOSO out-of-fold probabilities with split-half
  station calibration of the dust safety inflation delta.
Exports docs/evaluation.json and (with --export-model) the runtime model.
"""
import argparse
import collections
import csv
import datetime
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from fajrgate.features import FEATURES, CAUSES, derive, emission_flux  # noqa: E402
from fajrgate.triage import COSTS, mafraq_decide, realised_cost  # noqa: E402

DUST_CODES = ["DU", "DS", "SS", "BLDU", "BLSA", "DRDU", "DRSA"]


# ---------------------------------------------------------------- prepare
def prepare(workdir: str) -> list[dict]:
    stations = json.load(open(os.path.join(workdir, "stations.json")))
    all_rows = []
    for st in sorted(stations):
        days: dict[str, dict] = {}
        with open(os.path.join(workdir, f"metar_{st}.csv")) as fh:
            for r in csv.DictReader(fh):
                d, wx = r["valid"][:10], r.get("wxcodes") or ""
                try:
                    v = float(r["vsby"]) * 1.60934
                except (TypeError, ValueError):
                    v = None
                e = days.setdefault(d, {"n": 0, "dust": 0, "fog": 0, "rain": 0,
                                        "dust_sev": 0, "fog_sev": 0, "minv": 99.0})
                e["n"] += 1
                if v is not None:
                    e["minv"] = min(e["minv"], v)
                    if v < 5:
                        if any(c in wx for c in DUST_CODES) or " SA" in " " + wx:
                            e["dust"] = 1
                        if "FG" in wx or "BR" in wx:
                            e["fog"] = 1
                        if "RA" in wx or "DZ" in wx:
                            e["rain"] = 1
                    if v < 1:
                        if any(c in wx for c in DUST_CODES):
                            e["dust_sev"] = 1
                        if "FG" in wx:
                            e["fog_sev"] = 1
        mj = json.load(open(os.path.join(workdir, f"meteo_{st}.json")))
        h, elev = mj["hourly"], mj.get("elevation", 0)
        agg: dict[str, dict] = {}
        keys = ["temperature_2m", "dew_point_2m", "relative_humidity_2m",
                "precipitation", "pressure_msl", "wind_speed_10m",
                "wind_gusts_10m", "wind_direction_10m", "cloud_cover",
                "vapour_pressure_deficit", "et0_fao_evapotranspiration"]
        for i, t in enumerate(h["time"]):
            a = agg.setdefault(t[:10], collections.defaultdict(list))
            for k in keys:
                if h[k][i] is not None:
                    a[k].append(h[k][i])
        daily = {}
        for d, a in agg.items():
            if len(a["temperature_2m"]) < 20:
                continue
            spread = [t - dp for t, dp in zip(a["temperature_2m"], a["dew_point_2m"])]
            gust = np.array(a["wind_gusts_10m"])
            wdir = np.array(a["wind_direction_10m"][:len(gust)])
            gi = int(np.argmax(gust))
            daily[d] = {
                "tmax": max(a["temperature_2m"]), "tmin": min(a["temperature_2m"]),
                "rhmax": max(a["relative_humidity_2m"]), "rhmin": min(a["relative_humidity_2m"]),
                "spread_min": min(spread), "spread_mean": float(np.mean(spread)),
                "precip": sum(a["precipitation"]), "pressure": float(np.mean(a["pressure_msl"])),
                "wind_max": max(a["wind_speed_10m"]), "wind_mean": float(np.mean(a["wind_speed_10m"])),
                "gust_max": float(gust[gi]), "gust_dir": float(wdir[gi]),
                "cloud_mean": float(np.mean(a["cloud_cover"])), "cloud_min": min(a["cloud_cover"]),
                "vpd_max": max(a["vapour_pressure_deficit"]), "et0": sum(a["et0_fao_evapotranspiration"]),
            }
        dlist = sorted(daily)
        lat, lon = stations[st][0], stations[st][1]
        for idx, d in enumerate(dlist):
            if idx < 31:
                continue
            lab, prev = days.get(d), dlist[idx - 1]
            if not lab or lab["n"] < 12:
                continue
            if (datetime.date.fromisoformat(d) - datetime.date.fromisoformat(prev)).days != 1:
                continue
            cur, pv = daily[d], daily[prev]

            def window(n, key):
                return sum(daily[dlist[idx - k]][key] for k in range(1, n + 1))

            dsr = 60
            for k in range(1, 61):
                if daily[dlist[idx - k]]["precip"] > 1.0:
                    dsr = k
                    break
            sdm = dm = 0.0
            for k in range(1, 15):
                pvk = daily[dlist[idx - k]]
                dry = max(0.0, pvk["et0"] - pvk["precip"])
                align = 0.5 + 0.5 * math.cos(math.radians(cur["gust_dir"] - pvk["gust_dir"]))
                dm += 0.85 ** k * dry
                sdm += 0.85 ** k * dry * align
            doy = datetime.date.fromisoformat(d).timetuple().tm_yday
            plab = days.get(prev, {"dust": 0, "fog": 0, "rain": 0})
            row = {"station": st, "date": d, "lat": lat, "lon": lon, "elev": elev,
                   "dust": lab["dust"], "fog": lab["fog"], "rain": lab["rain"],
                   "dust_sev": lab["dust_sev"], "fog_sev": lab["fog_sev"],
                   "minv": lab["minv"], "nrep": lab["n"],
                   "prev_dust": plab["dust"], "prev_fog": plab["fog"], "prev_rain": plab["rain"],
                   "doy_sin": math.sin(2 * math.pi * doy / 365.25),
                   "doy_cos": math.cos(2 * math.pi * doy / 365.25),
                   "pressure_change": cur["pressure"] - pv["pressure"],
                   "precip_3d": window(3, "precip"), "precip_7d": window(7, "precip"),
                   "precip_14d": window(14, "precip"), "precip_30d": window(30, "precip"),
                   "et0_14d": window(14, "et0"), "days_since_rain": dsr,
                   "dryness_memory": dm, "sector_dryness_memory": sdm,
                   "prev_wind_max": pv["wind_max"], "prev_gust_max": pv["gust_max"],
                   "prev_rhmax": pv["rhmax"], "prev_spread_min": pv["spread_min"],
                   "prev_precip": pv["precip"],
                   "gust_dir_sin": math.sin(math.radians(cur["gust_dir"])),
                   "gust_dir_cos": math.cos(math.radians(cur["gust_dir"]))}
            row.update({k: cur[k] for k in ["tmax", "tmin", "rhmax", "rhmin", "spread_min",
                        "spread_mean", "precip", "pressure", "wind_max", "wind_mean",
                        "gust_max", "cloud_mean", "cloud_min", "vpd_max", "et0"]})
            row["trange"] = cur["tmax"] - cur["tmin"]
            all_rows.append(row)
    return all_rows


# ---------------------------------------------------------------- metrics
def auc(y, s):
    y, s = np.asarray(y, float), np.asarray(s, float)
    order = np.argsort(s)
    ranks = np.empty(len(s))
    ranks[order] = np.arange(1, len(s) + 1)
    ss = s[order]
    i = 0
    while i < len(ss):
        j = i
        while j + 1 < len(ss) and ss[j + 1] == ss[i]:
            j += 1
        if j > i:
            ranks[order[i:j + 1]] = ranks[order[i:j + 1]].mean()
        i = j + 1
    pos, neg = y.sum(), len(y) - y.sum()
    return float((ranks[y == 1].sum() - pos * (pos + 1) / 2) / (pos * neg))


def avg_precision(y, s):
    y = np.asarray(y, float)
    yy = y[np.argsort(-np.asarray(s, float))]
    tp = np.cumsum(yy)
    return float(((tp / np.arange(1, len(yy) + 1)) * yy).sum() / y.sum())


def brier(y, p):
    return float(np.mean((np.asarray(p) - np.asarray(y)) ** 2))


def ece(y, p, bins=10):
    y, p = np.asarray(y, float), np.asarray(p, float)
    out = 0.0
    for b in range(bins):
        m = (p >= b / bins) & (p < (b + 1) / bins if b < bins - 1 else p <= 1)
        if m.sum():
            out += m.mean() * abs(y[m].mean() - p[m].mean())
    return float(out)


# ---------------------------------------------------------------- models
def design(rows, feats, u0, beta):
    return np.array([[derive(r, u0, beta)[f] for f in feats] for r in rows], float)


class Logistic:
    def fit(self, X, y, lam=10.0, iters=150):
        self.mu, self.sd = X.mean(0), X.std(0) + 1e-9
        Z = np.hstack([np.ones((len(X), 1)), (X - self.mu) / self.sd])
        w = np.zeros(Z.shape[1])
        w[0] = math.log(y.mean() / (1 - y.mean()))
        for _ in range(iters):
            p = 1 / (1 + np.exp(-np.clip(Z @ w, -30, 30)))
            w -= Z.T @ (p - y) / len(y) + lam / len(y) * np.r_[0, w[1:]]
        self.w = w
        return self

    def predict(self, X):
        Z = np.hstack([np.ones((len(X), 1)), (X - self.mu) / self.sd])
        return 1 / (1 + np.exp(-np.clip(Z @ self.w, -30, 30)))


class StumpGBM:
    """Gradient-boosted decision stumps, histogram splits, logistic loss."""

    def fit(self, X, y, n_trees=180, lr=0.06, lam=5.0, nbins=32):
        self.edges, B = [], np.empty(X.shape, dtype=np.uint8)
        for j in range(X.shape[1]):
            qs = np.unique(np.quantile(X[:, j], np.linspace(0, 1, nbins + 1)[1:-1]))
            self.edges.append(qs)
            B[:, j] = np.searchsorted(qs, X[:, j])
        self.init = math.log(y.mean() / (1 - y.mean()))
        F = np.full(len(y), self.init)
        self.stumps = []
        for _ in range(n_trees):
            p = 1 / (1 + np.exp(-F))
            g, h = p - y, p * (1 - p)
            gtot, htot = g.sum(), h.sum()
            best = None
            for j in range(X.shape[1]):
                nb = len(self.edges[j]) + 1
                G = np.bincount(B[:, j], weights=g, minlength=nb)
                H = np.bincount(B[:, j], weights=h, minlength=nb)
                gl, hl = np.cumsum(G)[:-1], np.cumsum(H)[:-1]
                gr, hr = gtot - gl, htot - hl
                gain = gl ** 2 / (hl + lam) + gr ** 2 / (hr + lam) - gtot ** 2 / (htot + lam)
                k = int(np.argmax(gain))
                if best is None or gain[k] > best[0]:
                    best = (gain[k], j, k, gl[k], hl[k], gr[k], hr[k])
            _, j, k, gl, hl, gr, hr = best
            left, right = -gl / (hl + lam) * lr, -gr / (hr + lam) * lr
            thr = float(self.edges[j][k]) if k < len(self.edges[j]) else float("inf")
            self.stumps.append((j, thr, float(left), float(right)))
            F += np.where(B[:, j] <= k, left, right)
        return self

    def raw(self, X):
        F = np.full(len(X), self.init)
        for j, thr, left, right in self.stumps:
            F += np.where(X[:, j] <= thr, left, right)
        return F

    def predict(self, X):
        return 1 / (1 + np.exp(-self.raw(X)))


def fit_physics(rows):
    """Grid-fit adapted emission threshold (u0, beta) on dust AUC."""
    y = np.array([r["dust"] for r in rows], float)
    best = None
    for u0 in (4.0, 5.0, 6.0, 7.0, 8.0, 9.0):
        for beta in (0.0, 0.15, 0.3, 0.45, 0.6, 0.9, 1.2):
            s = [derive(r, u0, beta)["emission_flux_adapted"] for r in rows]
            a = auc(y, s)
            if best is None or a > best[0]:
                best = (a, u0, beta)
    return best[1], best[2]


# ---------------------------------------------------------------- policy
def policy_backtest(rows, oof, stations_a, stations_b):
    """MAFRAQ vs alternatives on LOSO out-of-fold probabilities.

    The dust safety inflation is calibrated on one half of stations and
    evaluated on the other, both ways, so the reported cost never tunes on
    its own test stations.  Two inflation forms are measured: MAFRAQ odds
    inflation (kappa) and the legacy additive delta, at the same declared
    missed-dust tolerance (school action still "normal" on a real dust
    day).  Missed-dust rates are reported for every policy, including the
    pure cost-optimal mode (kappa=1), so the safety/cost trade is explicit.
    """
    def missed(idxs, **kw):
        dust_days = [i for i in idxs if rows[i]["dust"]]
        return (sum(1 for i in dust_days
                    if mafraq_decide(oof[i], "school", **kw)["action"] == "normal")
                / max(len(dust_days), 1))

    def choose_kappa(idxs, tolerance=0.20):
        for kappa in (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 6.0, 7.0, 8.0, 10.0):
            if missed(idxs, safety_odds=kappa) <= tolerance:
                return kappa
        return 10.0

    def choose_delta(idxs, tolerance=0.20):
        for delta in [x / 100 for x in range(0, 61, 2)]:
            if missed(idxs, delta_dust=delta) <= tolerance:
                return delta
        return 0.60

    def evaluate(idxs, kappa, delta):
        out = {}
        for activity in COSTS:
            costs = {"mafraq": 0.0, "mafraq_additive_delta": 0.0,
                     "mafraq_no_safety": 0.0, "argmax_cause": 0.0,
                     "single_threshold": 0.0, "always_normal": 0.0, "oracle": 0.0}
            actions = {"mafraq": collections.Counter(),
                       "single_threshold": collections.Counter()}
            for i in idxs:
                r, probs = rows[i], oof[i]
                truth = {c: r[c] for c in CAUSES}
                a_mafraq = mafraq_decide(probs, activity, safety_odds=kappa)["action"]
                a_add = mafraq_decide(probs, activity, delta_dust=delta)["action"]
                a_none = mafraq_decide(probs, activity)["action"]
                top = max(CAUSES, key=lambda c: probs[c])
                a_argmax = {"school": {"dust": "remote_day", "fog": "delay_2h", "rain": "delay_2h"},
                            "road": {"dust": "slow_convoy", "fog": "hold_travel", "rain": "slow_convoy"},
                            "outdoor_work": {"dust": "stop_outdoor", "fog": "normal", "rain": "stop_outdoor"}
                            }[activity][top] if probs[top] >= 0.30 else "normal"
                p_any = 1 - (1 - probs["dust"]) * (1 - probs["fog"]) * (1 - probs["rain"])
                a_single = {"school": "remote_day", "road": "hold_travel",
                            "outdoor_work": "stop_outdoor"}[activity] if p_any >= 0.30 else "normal"
                a_oracle = min(COSTS[activity], key=lambda a: realised_cost(a, activity, truth))
                costs["mafraq"] += realised_cost(a_mafraq, activity, truth)
                costs["mafraq_additive_delta"] += realised_cost(a_add, activity, truth)
                costs["mafraq_no_safety"] += realised_cost(a_none, activity, truth)
                costs["argmax_cause"] += realised_cost(a_argmax, activity, truth)
                costs["single_threshold"] += realised_cost(a_single, activity, truth)
                costs["always_normal"] += realised_cost("normal", activity, truth)
                costs["oracle"] += realised_cost(a_oracle, activity, truth)
                actions["mafraq"][a_mafraq] += 1
                actions["single_threshold"][a_single] += 1
            n = len(idxs)
            out[activity] = {
                "cost_per_1000_days": {k: round(1000 * v / n, 1) for k, v in costs.items()},
                "mafraq_action_share": {k: round(v / n, 4) for k, v in actions["mafraq"].items()},
                "single_threshold_action_share": {k: round(v / n, 4)
                                                  for k, v in actions["single_threshold"].items()},
            }
        dust_days = [i for i in idxs if rows[i]["dust"]]
        single_missed = sum(
            1 for i in dust_days
            if 1 - (1 - oof[i]["dust"]) * (1 - oof[i]["fog"]) * (1 - oof[i]["rain"]) < 0.30)
        out["school_missed_dust_rate"] = {
            "mafraq": round(missed(idxs, safety_odds=kappa), 4),
            "mafraq_additive_delta": round(missed(idxs, delta_dust=delta), 4),
            "mafraq_no_safety": round(missed(idxs), 4),
            "single_threshold": round(single_missed / max(len(dust_days), 1), 4),
        }
        return out

    idx_a = [i for i, r in enumerate(rows) if r["station"] in stations_a]
    idx_b = [i for i, r in enumerate(rows) if r["station"] in stations_b]
    kappa_a, kappa_b = choose_kappa(idx_a), choose_kappa(idx_b)
    delta_a, delta_b = choose_delta(idx_a), choose_delta(idx_b)
    return {
        "tolerance_missed_dust": 0.20,
        "kappa_calibrated_on_a": kappa_a, "kappa_calibrated_on_b": kappa_b,
        "delta_calibrated_on_a": delta_a, "delta_calibrated_on_b": delta_b,
        "eval_on_b": evaluate(idx_b, kappa_a, delta_a),
        "eval_on_a": evaluate(idx_a, kappa_b, delta_b),
    }


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default="data-work")
    ap.add_argument("--out", default="docs/evaluation.json")
    ap.add_argument("--export-model", action="store_true")
    ap.add_argument("--skip-loso", action="store_true", help="dev only")
    ap.add_argument("--loso-part", help="i/n: run only this LOSO shard then exit")
    ap.add_argument("--ablation-only", help="comma list: run only these ablations then exit")
    args = ap.parse_args()

    cache = os.path.join(args.workdir, "prepared.json")
    if os.path.exists(cache):
        rows = json.load(open(cache))
    else:
        rows = prepare(args.workdir)
        json.dump(rows, open(cache, "w"))
    stations = sorted(set(r["station"] for r in rows))
    print(f"rows={len(rows)} stations={len(stations)}", flush=True)
    ev = {"rows": len(rows), "stations": stations,
          "base_rates": {c: round(float(np.mean([r[c] for r in rows])), 4) for c in CAUSES},
          "events": {c: int(sum(r[c] for r in rows)) for c in CAUSES},
          "severe_events": {"dust_sev": int(sum(r["dust_sev"] for r in rows)),
                            "fog_sev": int(sum(r["fog_sev"] for r in rows))}}

    # ---- LOSO
    oof = [dict() for _ in rows]
    loso = {c: {"gbm_y": [], "gbm_s": [], "lr_y": [], "lr_s": [],
                "per_station": {}} for c in CAUSES}
    phys_fixed_y, phys_fixed_s, phys_adapt_s = [], [], []
    part = None
    if args.loso_part:
        pi, pn = (int(x) for x in args.loso_part.split("/"))
        part = (pi, pn)
        ckpt_path = os.path.join(args.workdir, f"loso_checkpoint_{pi}.json")
    else:
        ckpt_path = os.path.join(args.workdir, "loso_checkpoint.json")
    done_stations = []
    import glob as _glob
    for path in sorted(_glob.glob(os.path.join(args.workdir, "loso_checkpoint*.json"))):
        ck = json.load(open(path))
        for i, d in enumerate(ck["oof"]):
            if d:
                oof[i] = d
        for c in CAUSES:
            for k in ("gbm_y", "gbm_s", "lr_y", "lr_s"):
                loso[c][k] += ck["loso"][c][k]
            loso[c]["per_station"].update(ck["loso"][c]["per_station"])
        phys_fixed_y += ck["phys"][0]; phys_fixed_s += ck["phys"][1]
        phys_adapt_s += ck["phys"][2]
        done_stations += ck["done"]
    if done_stations:
        print("resuming LOSO, done:", sorted(set(done_stations)), flush=True)
    my_stations = stations[part[0]::part[1]] if part else stations
    if not args.skip_loso:
        for st in my_stations:
            if st in done_stations:
                continue
            tr = [r for r in rows if r["station"] != st]
            te_idx = [i for i, r in enumerate(rows) if r["station"] == st]
            te = [rows[i] for i in te_idx]
            u0, beta = fit_physics(tr)
            Xtr, Xte = design(tr, FEATURES, u0, beta), design(te, FEATURES, u0, beta)
            for cause in CAUSES:
                ytr = np.array([r[cause] for r in tr], float)
                yte = np.array([r[cause] for r in te], float)
                gbm = StumpGBM().fit(Xtr, ytr)
                s_gbm = gbm.predict(Xte)
                s_lr = Logistic().fit(Xtr, ytr).predict(Xte)
                for i, p in zip(te_idx, s_gbm):
                    oof[i][cause] = float(p)
                loso[cause]["gbm_y"] += list(yte); loso[cause]["gbm_s"] += list(s_gbm)
                loso[cause]["lr_y"] += list(yte); loso[cause]["lr_s"] += list(s_lr)
                if yte.sum() >= 20:
                    loso[cause]["per_station"][st] = {
                        "events": int(yte.sum()), "days": len(te),
                        "gbm_auc": round(auc(yte, s_gbm), 4),
                        "gbm_ap": round(avg_precision(yte, s_gbm), 4)}
            phys_fixed_y += [r["dust"] for r in te]
            phys_fixed_s += [emission_flux(r["gust_max"], 7.0) for r in te]
            phys_adapt_s += [derive(r, u0, beta)["emission_flux_adapted"] for r in te]
            done_stations.append(st)
            json.dump({"oof": oof, "loso": loso, "done": done_stations,
                       "phys": [phys_fixed_y, phys_fixed_s, phys_adapt_s]},
                      open(ckpt_path, "w"))
            print("LOSO", st, flush=True)
        if part:
            print("shard done", part, flush=True)
            return
        ev["loso"] = {}
        for cause in CAUSES:
            y = np.array(loso[cause]["gbm_y"]); s = np.array(loso[cause]["gbm_s"])
            yl = np.array(loso[cause]["lr_y"]); sl = np.array(loso[cause]["lr_s"])
            per = loso[cause]["per_station"]
            ev["loso"][cause] = {
                "gbm_auc": round(auc(y, s), 4), "gbm_ap": round(avg_precision(y, s), 4),
                "gbm_brier": round(brier(y, s), 4), "gbm_ece": round(ece(y, s), 4),
                "logistic_auc": round(auc(yl, sl), 4),
                "logistic_ap": round(avg_precision(yl, sl), 4),
                "median_station_auc": round(float(np.median(
                    [v["gbm_auc"] for v in per.values()])), 4) if per else None,
                "per_station": per}
        # baselines on identical rows
        ev["baselines_loso_rows"] = {}
        for cause in CAUSES:
            y = np.array([r[cause] for r in rows], float)
            ev["baselines_loso_rows"][cause] = {
                "climatology_ap": round(float(y.mean()), 4),
                "persistence_auc": round(auc(y, [r[f"prev_{cause}"] for r in rows]), 4),
                "persistence_ap": round(avg_precision(y, [r[f"prev_{cause}"] for r in rows]), 4)}
        ev["adapted_algorithm"] = {
            "fixed_threshold_flux_auc": round(auc(phys_fixed_y, phys_fixed_s), 4),
            "fixed_threshold_flux_ap": round(avg_precision(phys_fixed_y, phys_fixed_s), 4),
            "adapted_flux_auc": round(auc(phys_fixed_y, phys_adapt_s), 4),
            "adapted_flux_ap": round(avg_precision(phys_fixed_y, phys_adapt_s), 4),
            "note": "u0/beta grid-fitted per fold on training stations only"}
        half = len(stations) // 2
        ev["policy_backtest"] = policy_backtest(rows, oof, set(stations[:half]),
                                                set(stations[half:]))
        # season breakdown of dust misses (school, delta from other half approx 0.1)
        ev["oof_saved"] = False

    # ---- temporal holdout
    tr = [r for r in rows if r["date"] <= "2022-12-31"]
    te = [r for r in rows if r["date"] > "2022-12-31"]
    u0, beta = fit_physics(tr)
    Xtr, Xte = design(tr, FEATURES, u0, beta), design(te, FEATURES, u0, beta)
    ev["temporal_holdout"] = {"train_days": len(tr), "test_days": len(te)}
    for cause in CAUSES:
        ytr = np.array([r[cause] for r in tr], float)
        yte = np.array([r[cause] for r in te], float)
        s = StumpGBM().fit(Xtr, ytr).predict(Xte)
        sl = Logistic().fit(Xtr, ytr).predict(Xte)
        ev["temporal_holdout"][cause] = {
            "gbm_auc": round(auc(yte, s), 4), "gbm_ap": round(avg_precision(yte, s), 4),
            "logistic_auc": round(auc(yte, sl), 4),
            "logistic_ap": round(avg_precision(yte, sl), 4),
            "events": int(yte.sum())}
    print("temporal done", flush=True)

    # ---- grouped station-fold ablations (6 folds)
    folds = [stations[i::6] for i in range(6)]
    ablation_sets = {
        "full": FEATURES,
        "no_sector_memory": [f for f in FEATURES if f != "sector_dryness_memory"],
        "no_antecedent": [f for f in FEATURES if f not in (
            "precip_3d", "precip_7d", "precip_14d", "precip_30d", "et0_14d",
            "days_since_rain", "dryness_memory", "sector_dryness_memory")],
        "no_persistence": [f for f in FEATURES if not f.startswith("prev_")],
        "no_physics": [f for f in FEATURES if f not in (
            "emission_flux_adapted", "fog_saturation_index")],
    }
    ev["ablations_grouped6"] = {}
    for name, feats in ablation_sets.items():
        cache_p = os.path.join(args.workdir, f"ablation_{name}.json")
        if os.path.exists(cache_p):
            ev["ablations_grouped6"][name] = json.load(open(cache_p))
            continue
        if args.ablation_only and name not in args.ablation_only.split(","):
            continue
        ev["ablations_grouped6"][name] = {}
        for cause in CAUSES:
            ys, ss = [], []
            for fold in folds:
                tr = [r for r in rows if r["station"] not in fold]
                te = [r for r in rows if r["station"] in fold]
                u0f, betaf = fit_physics(tr)
                m = StumpGBM().fit(design(tr, feats, u0f, betaf),
                                   np.array([r[cause] for r in tr], float))
                ss += list(m.predict(design(te, feats, u0f, betaf)))
                ys += [r[cause] for r in te]
            ev["ablations_grouped6"][name][cause] = {
                "auc": round(auc(ys, ss), 4), "ap": round(avg_precision(ys, ss), 4)}
        json.dump(ev["ablations_grouped6"][name],
                  open(os.path.join(args.workdir, f"ablation_{name}.json"), "w"))
        print("ablation", name, flush=True)
    if args.ablation_only:
        print("ablation shard done", flush=True)
        return

    # ---- final model on all data; Platt from grouped OOF (full features)
    u0, beta = fit_physics(rows)
    ev["physics_global"] = {"u0": u0, "beta": beta}
    if args.export_model:
        X = design(rows, FEATURES, u0, beta)
        medians = {f: float(np.median(X[:, j])) for j, f in enumerate(FEATURES)}
        heads = {}
        for cause in CAUSES:
            y = np.array([r[cause] for r in rows], float)
            # grouped OOF raw scores for Platt
            oof_raw = np.zeros(len(rows))
            for fold in folds:
                tri = [i for i, r in enumerate(rows) if r["station"] not in fold]
                tei = [i for i, r in enumerate(rows) if r["station"] in fold]
                m = StumpGBM().fit(X[tri], y[tri])
                oof_raw[tei] = m.raw(X[tei])
            # Platt: logistic on raw score
            pl = Logistic().fit(oof_raw.reshape(-1, 1), y, lam=1.0, iters=300)
            a = float(pl.w[1] / pl.sd[0])
            b = float(pl.w[0] - pl.w[1] * pl.mu[0] / pl.sd[0])
            final = StumpGBM().fit(X, y)
            heads[cause] = {
                "init": final.init,
                "stumps": [{"feature": FEATURES[j], "threshold": thr,
                            "left": left, "right": right}
                           for j, thr, left, right in final.stumps],
                "platt": {"a": a, "b": b}}
            print("export head", cause, flush=True)
        kappa = 5.0
        if not args.skip_loso:
            pb = ev["policy_backtest"]
            kappa = round(math.sqrt(pb["kappa_calibrated_on_a"]
                                    * pb["kappa_calibrated_on_b"]), 3)
        model = {"version": "0.1.0", "features": FEATURES, "medians": medians,
                 "heads": heads, "physics": {"u0": u0, "beta": beta},
                 "mafraq": {"safety_odds": kappa, "tolerance_missed_dust": 0.20},
                 "trained_on": "IEM METAR labels + Open-Meteo ERA5 aggregates, 2016-2025",
                 "stations": stations, "days": len(rows)}
        path = os.path.join(os.path.dirname(__file__), "..", "src", "fajrgate",
                            "data", "model.json")
        json.dump(model, open(path, "w"))
        print("model exported", path, os.path.getsize(path))

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    json.dump(ev, open(args.out, "w"), indent=1)
    print(json.dumps({k: ev[k] for k in ("rows", "base_rates", "events")}, indent=1))
    if "loso" in ev:
        for c in CAUSES:
            print(c, ev["loso"][c]["gbm_auc"], ev["loso"][c]["gbm_ap"],
                  "lr", ev["loso"][c]["logistic_auc"], ev["loso"][c]["logistic_ap"])
        print("adapted", ev["adapted_algorithm"])
        print("policy", json.dumps(ev["policy_backtest"], indent=1)[:2000])


if __name__ == "__main__":
    main()
