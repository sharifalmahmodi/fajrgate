#!/usr/bin/env python3
"""Fetch training data: IEM METAR labels + Open-Meteo ERA5 aggregates.

METAR reports are public operational data archived by the Iowa Environmental
Mesonet (attribution: Iowa State University IEM).  ERA5 via Open-Meteo is
CC BY 4.0.  Raw data is NOT bundled in the repository; this script rebuilds
it under --workdir (default: data-work/).
"""
import argparse
import csv
import json
import os
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

STATIONS = ["OERK", "OEJN", "OEDF", "OEMA", "OEAH", "OEGN", "OMDB", "OMAA",
            "OMSJ", "OMRK", "OTHH", "OBBI", "OOMS", "OOSA", "OJAI", "OJAM",
            "ORBI", "ORER", "OSDI", "OLBA", "HECA", "HEAX", "HELX", "DTTA",
            "DAAG", "GMMN", "HSSS"]
# Excluded after inspection (too sparse in IEM): OYAA/OYSN/OYRN (Yemen),
# HLLT (Libya), OKBK (Kuwait).  Printed here, not hidden.
VARS = ("temperature_2m,dew_point_2m,relative_humidity_2m,precipitation,"
        "pressure_msl,wind_speed_10m,wind_gusts_10m,wind_direction_10m,"
        "cloud_cover,vapour_pressure_deficit,et0_fao_evapotranspiration")


def fetch_metar(station: str, workdir: str) -> tuple[str, float, float]:
    out = os.path.join(workdir, f"metar_{station}.csv")
    if not (os.path.exists(out) and os.path.getsize(out) > 1000):
        params = {"station": station, "data": ["vsby", "wxcodes"],
                  "year1": 2016, "month1": 1, "day1": 1,
                  "year2": 2026, "month2": 1, "day2": 1, "tz": "Etc/UTC",
                  "format": "onlycomma", "latlon": "yes", "missing": "empty",
                  "trace": "T", "direct": "no", "report_type": [3, 4]}
        url = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?" + \
            urllib.parse.urlencode(params, doseq=True)
        txt = urllib.request.urlopen(url, timeout=300).read().decode()
        open(out, "w").write(txt)
        time.sleep(0.5)
    with open(out) as fh:
        first = next(csv.DictReader(fh))
    return station, float(first["lat"]), float(first["lon"])


def fetch_meteo(args: tuple[str, float, float, str]) -> str:
    station, lat, lon, workdir = args
    out = os.path.join(workdir, f"meteo_{station}.json")
    if os.path.exists(out) and os.path.getsize(out) > 100000:
        return station + " cached"
    params = {"latitude": lat, "longitude": lon, "start_date": "2016-01-01",
              "end_date": "2025-12-31", "hourly": VARS, "timezone": "UTC"}
    url = "https://archive-api.open-meteo.com/v1/archive?" + urllib.parse.urlencode(params)
    data = urllib.request.urlopen(url, timeout=300).read()
    open(out, "wb").write(data)
    return station


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default="data-work")
    args = ap.parse_args()
    os.makedirs(args.workdir, exist_ok=True)
    coords = [fetch_metar(st, args.workdir) for st in STATIONS]
    print("METAR done:", [c[0] for c in coords])
    with ThreadPoolExecutor(max_workers=6) as ex:
        for r in ex.map(fetch_meteo, [(s, la, lo, args.workdir) for s, la, lo in coords]):
            print("meteo", r, flush=True)
    json.dump({s: [la, lo] for s, la, lo in coords},
              open(os.path.join(args.workdir, "stations.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
