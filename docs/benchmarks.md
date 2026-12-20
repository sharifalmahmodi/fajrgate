# Benchmarks: leave-one-station-out skill, ablations, policy frontier

All numbers from `scripts/train.py` on real data; raw JSON in
`docs/evaluation.json`. Reproduce: `scripts/fetch_data.py` then
`scripts/train.py --export-model`. Training inputs are ERA5 daily
aggregates (forecast proxy, disclosed); labels are METAR present-weather
codes with visibility < 5 km. Yemen (OYAA/OYSN/OYRN), Libya (HLLT) and
Kuwait (OKBK) stations were too sparse in the IEM archive and are excluded
- printed here, not hidden. Yemeni use is therefore a pilot claim only.

## Headline (LOSO, 27 stations, 94,579 station-days, 2016-2025)
| Cause | Events | Base rate | AUC | AP | Brier | ECE | Logistic AUC/AP | Persistence AUC/AP | Median station AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dust | 5,730 | 0.061 | 0.817 | 0.302 | 0.049 | 0.007 | 0.831/0.320 | 0.643/0.155 | 0.832 |
| fog | 8,618 | 0.091 | 0.910 | 0.586 | 0.054 | 0.009 | 0.905/0.572 | 0.729/0.372 | 0.921 |
| rain | 3,220 | 0.034 | 0.953 | 0.532 | 0.022 | 0.004 | 0.948/0.516 | 0.676/0.200 | 0.943 |

## Per-station AUC (stations with >= 20 events for that cause)
| Station | Dust AUC (events) | Fog AUC (events) | Rain AUC (events) |
|---|---|---|---|
| DAAG | 0.919 (21) | 0.793 (656) | 0.938 (239) |
| DTTA | - | 0.932 (120) | 0.896 (87) |
| GMMN | - | 0.793 (1254) | 0.941 (301) |
| HEAX | 0.904 (41) | 0.876 (258) | - |
| HECA | 0.864 (220) | 0.809 (830) | 0.945 (42) |
| HELX | 0.914 (91) | - | - |
| HSSS | 0.789 (301) | - | 0.788 (26) |
| OBBI | 0.821 (190) | 0.940 (118) | 0.963 (49) |
| OEAH | 0.861 (651) | 0.943 (238) | 0.939 (65) |
| OEDF | 0.841 (330) | 0.921 (364) | 0.978 (51) |
| OEGN | 0.741 (320) | 0.725 (30) | 0.840 (95) |
| OEJN | 0.741 (147) | - | - |
| OEMA | 0.755 (210) | - | 0.909 (55) |
| OERK | 0.848 (476) | 0.979 (94) | 0.954 (81) |
| OJAI | 0.833 (475) | 0.898 (975) | 0.966 (306) |
| OJAM | 0.777 (482) | 0.902 (661) | 0.965 (459) |
| OLBA | 0.846 (30) | 0.673 (101) | 0.939 (195) |
| OMAA | 0.832 (307) | 0.941 (216) | 0.952 (44) |
| OMDB | 0.764 (220) | 0.944 (88) | 0.945 (46) |
| OMRK | 0.826 (148) | 0.813 (410) | 0.959 (51) |
| OMSJ | 0.809 (169) | 0.939 (262) | 0.943 (30) |
| OOMS | 0.726 (45) | 0.771 (124) | - |
| OOSA | 0.860 (20) | 0.956 (470) | 0.895 (561) |
| ORBI | 0.737 (443) | 0.943 (396) | 0.943 (120) |
| ORER | 0.851 (204) | 0.951 (363) | 0.953 (180) |
| OSDI | 0.850 (47) | 0.918 (442) | 0.942 (66) |
| OTHH | 0.782 (127) | 0.927 (106) | 0.978 (24) |

Weak stations are the point of this table: coding practice and local
regime differ, and a deployment at a weak-transfer site needs local
outcome logging before trusting the sheet.

## Temporal holdout (train <= 2022, test 2023+)
Train 67,125 days, test 27,454 days.

| Cause | AUC | AP | Logistic AUC | Events |
|---|---:|---:|---:|---:|
| dust | 0.843 | 0.262 | 0.828 | 1,309 |
| fog | 0.932 | 0.653 | 0.925 | 2,436 |
| rain | 0.963 | 0.654 | 0.953 | 990 |

## Ablations (grouped 6-fold station CV)
| Variant | Dust AUC/AP | Fog AUC/AP | Rain AUC/AP |
|---|---|---|---|
| full | 0.825/0.315 | 0.909/0.585 | 0.952/0.528 |
| no_sector_memory | 0.825/0.314 | 0.909/0.585 | 0.952/0.528 |
| no_antecedent | 0.825/0.314 | 0.909/0.584 | 0.952/0.527 |
| no_persistence | 0.781/0.232 | 0.887/0.514 | 0.950/0.521 |
| no_physics | 0.824/0.311 | 0.909/0.586 | 0.952/0.528 |

Reading: persistence (yesterday's cause) is the strongest single signal;
physics features add little inside the full model - their value is the
standalone adapted-flux result and interpretability, and that small
marginal is printed rather than inflated. Sector dryness memory inside
the model is likewise marginal.

## Adapted emission flux, before/after (identical LOSO rows)
| Flux variant (dust label, identical LOSO rows) | AUC | AP |
|---|---:|---:|
| Fixed threshold (original scheme) | 0.740 | 0.172 |
| Sector-dryness modulation (first attempt, rejected) | 0.735 | 0.169 |
| Humidity-modulated threshold (shipped) | 0.750 | 0.188 |

## MAFRAQ policy backtest (split-half station calibration)
| Eval half (kappa calibrated on other) | Activity | MAFRAQ safety (odds) | Additive delta | No safety | Argmax cause | Single threshold | Always normal | Oracle |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| A (kappa=6.0) | school | 1272.1 | 1751.1 | 854.9 | 896.5 | 1067.8 | 1167.7 | 190.7 |
| A (kappa=6.0) | road | 1325.5 | 1740.9 | 991.6 | 1066.6 | 1105.4 | 1417.9 | 159.0 |
| A (kappa=6.0) | outdoor_work | 1126.6 | 1292.5 | 671.3 | 781.2 | 980.6 | 816.5 | 254.0 |
| B (kappa=4.5) | school | 1172.3 | 1392.2 | 907.0 | 954.3 | 1074.0 | 1242.9 | 239.8 |
| B (kappa=4.5) | road | 1175.3 | 1486.7 | 956.5 | 1042.7 | 1025.4 | 1495.6 | 167.3 |
| B (kappa=4.5) | outdoor_work | 1063.7 | 1315.4 | 767.1 | 851.2 | 1021.8 | 915.6 | 287.2 |

Missed-dust rate (school still "normal" on a real dust day; tolerance 20%):

| Eval half | MAFRAQ safety | Additive delta | No safety | Single threshold |
|---|---:|---:|---:|---:|
| A | 14.9% | 9.4% | 64.0% | 70.6% |
| B | 26.7% | 21.7% | 62.0% | 69.6% |

## Error analysis
- **Dust is hardest.** Daily aggregates cannot see convective outflows or
  upstream emission timing; dust AUC 0.817 vs fog 0.910 and
  rain 0.953. The safety inflation exists precisely because the
  dust head alone misses too much at cost-optimal thresholds.
- **Missed dust at cost-optimal mode is ~63%.** Declared default costs
  price a remote day at 3 vs a missed dust day at 10; with dust base rate
  6%, expected-cost minimisation usually chooses "normal". Owners who
  value missed dust more must either raise that cost or accept safety
  mode's burden - MAFRAQ makes the choice explicit instead of hiding it.
- **Kappa transfer drift.** Kappa calibrated on one station half can miss
  the 20% tolerance on the other half (table above). Recalibrate kappa on
  local outcome logs after the first season.
- **Cause co-occurrence.** Multi-cause days are charged the worst realised
  cause in the backtest; the conflict flag is the operational mitigation.
- **ERA5 proxy gap.** Real forecast aggregates carry forecast error ERA5
  does not; expect some skill degradation in live use, bounded by the
  temporal holdout and corrected by outcome logging.
