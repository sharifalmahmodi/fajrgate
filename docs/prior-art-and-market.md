# Prior art and market

Searched 2026-12-20. Claims below are limited to the searched sources;
FajrGate does not claim to be first in the world at anything.

## The suffering, quantified (named sources)
- **Sand/dust storms affect ~330 million people in more than 150 countries**
  (WMO Airborne Dust Bulletin 2025). About 2 billion tonnes of dust enter
  the atmosphere yearly. Between 2018-2022 ~3.8 billion people were exposed
  to dust above WHO safe thresholds (WMO/WHO index via UN News, Jul 2025).
- **Middle East & North Africa losses ~US$150 billion/year, ~2.5% of
  regional GDP** (UN ESCWA executive secretary, via UN News/Al Jazeera,
  Jul 2025). US wind/dust erosion damage US$154B in 2017 (Nature study via
  WMO).
- **Iraq, April 2025:** one dust storm sent ~3,700-4,000 people to hospital
  with breathing problems, closed Basra/Najaf airports and schools; Kuwait
  moved schools remote on 15 Apr 2025 (NASA Earth Observatory; AFP).
  May 2022: 5,000+ hospitalised, airports/schools/offices closed, Baghdad
  visibility 300 m (AFP). West Asia Dec 2024 winter dust storm: flight
  cancellations, widespread school closures (WMO).
- **Fog on roads:** FHWA estimates >38,700 fog crashes/year in the US,
  >600 killed, >16,300 injured. UAE Ghantoot fog pileup (11 Mar 2008):
  60 vehicles, 3 killed, 277 injured (Gulf News/Reuters via Wikipedia).
- Demand evidence: governments already close schools/airports for dust and
  delay travel for fog - the decision exists daily; what is missing at the
  last mile is a cause-specific, offline, Arabic decision aid with measured
  station-transfer skill. 2025-2034 is the UN Decade on Combating Sand and
  Dust Storms.

## Who pays
School districts / education ministries (remote-day and delay decisions),
road authorities and fleet operators (hold/convoy decisions), construction
and outdoor-work employers (respirator/stop decisions, duty-of-care),
airports/ports as secondary users. Open core; paid layer = local calibration
packs (station fitting, cost-matrix workshops, outcome-log review, alert
integration). No customers or revenue are claimed yet.

## Prior art found, and the gap
- **WMO SDS-WAS / Barcelona Dust Regional Center / CAMS:** operational
  multi-model dust concentration forecasts. Stronger physics; gridded
  products needing connectivity and expertise; dust only, no activity
  actions, no offline Arabic sheet.
- **"Dust Warnings with Statistical Guarantees" (Preprints.org, Dec 2026):**
  transport-aware CAMS correction + conformal risk control for dust days at
  23 Saudi/Gulf airports, open code. Closest neighbour. Dust-only,
  CAMS-dependent, airport framing; no fog/rain cause triage, no activity
  cost routing, no offline zero-dependency tool.
- **Physics-guided ML dust visibility (Sci Rep 2026, Kumtag):** ordinal
  visibility grades post-processing ECMWF; explicitly may not generalise
  to fog-haze mixed scenarios.
- **Fog ML:** FogNet (3D CNN on NWP+SST, US port airport), NWC SAF
  nowcasting AI (satellite+METAR notebooks), UAE airport visibility ML
  (2023, GPR best). Fog/visibility only, infrastructure-heavy.
- **UAE spatiotemporal accident prediction (RIT thesis 2026):** Dubai Police
  accident data + weather; accident frequency, not cause triage actions.

**Gap within searched sources:** no offline zero-dependency tool combining
(1) cause-specific (dust/fog/rain) low-visibility probabilities for
tomorrow from forecast aggregates, (2) leave-one-station-out proof across
Arab stations on real METAR labels, (3) activity-specific action routing
under a declared cost matrix with a calibrated safety bound, and
(4) an Arabic RTL dawn sheet. FajrGate claims only that combination.

## Alternatives rejected during scouting (same run)
Dust-only EWS (Dec 2026 preprint above - derivative), water-point
future-failure prediction (measured temporal AUC 0.56-0.58 on full WPdx+;
too weak), cholera EWS (NASA/Met Office Yemen tool + 2026 models; district
data access), Mediterranean wildfire danger (Mesogeos/EFFIS/fwi-chain/
2026 benchmarks - crowded).
