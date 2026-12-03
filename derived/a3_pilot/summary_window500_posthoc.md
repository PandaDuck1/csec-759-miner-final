## Table 1. Per configuration (each row = runs of that case ID)

| case | runs | triggered | requests to trigger (each) | median req | time to trigger s (each) | median s | requests/min (mean) | 4xx share % (mean) | pass rate % first 500 resp (mean) | preproc s |
|---|---|---|---|---|---|---|---|---|---|---|
| Cb | 3 | 3/3 | 3, 1, 2 | 2 | 2.342, 0.032, 1.581 | 1.581 | 56.6 | 37.3 | - | 0 |
| Cp | 3 | 3/3 | 30, 6, 1 | 6 | 25.945, 7.004, 0.032 | 7.004 | 69.4 | 37.3 | - | 0.043185 |
| Pa | 3 | 3/3 | 3, 29, 2 | 3 | 1.357, 31.252, 1.623 | 1.623 | 54.7 | 61.6 | - | 0.047946 |
| Pb | 3 | 0/3 | - | - | - | - | 83.5 | 49.9 | 49.5 | 0 |
| Pp | 3 | 3/3 | 11, 12, 1 | 11 | 7.724, 14.241, 0.03 | 7.724 | 73.3 | 36.1 | - | 0.053202 |
| Pw | 3 | 3/3 | 6, 2, 3 | 3 | 6.403, 1.445, 1.398 | 1.445 | 64.8 | 52.1 | 49.3 | 0.053202 |
| Pz | 3 | 0/3 | - | - | - | - | 83.1 | 49.6 | 51.2 | 0.050197 |
| Vb | 3 | 3/3 | 10, 31, 21 | 21 | 9.514, 25.896, 24.618 | 24.618 | 65.8 | 55.6 | - | 0 |
| Vp | 3 | 3/3 | 12, 18, 7 | 12 | 8.815, 13.795, 6.675 | 8.815 | 81.5 | 48.2 | - | 0.046784 |

## Table 2. Baseline vs prototype (primary, control, variant)

| family | baseline | prototype | trigger b -> p | median requests to trigger b -> p | median time s b -> p | verdict vs expectation |
|---|---|---|---|---|---|---|
| P primary | Pb | Pp | 0/3 -> 3/3 | - -> 11 | - -> 7.724 | see notes/prediction.md |
| C control | Cb | Cp | 3/3 -> 3/3 | 2 -> 6 | 1.581 -> 7.004 | see notes/prediction.md |
| V variant | Vb | Vp | 3/3 -> 3/3 | 21 -> 12 | 24.618 -> 8.815 | see notes/prediction.md |

## Table 3. Regression: pass rate over the first 500 responses (tolerance = max(5 pp, baseline run-to-run range), A2 plan)

| comparison | baseline values | prototype values | delta of means (pp) | tolerance (pp) | within tolerance |
|---|---|---|---|---|---|
| Pb -> Pw | 51.6, 44.4, 52.6 | 48.6, 50.0, 49.4 | -0.2 | 8.2 | yes |

Definitions: trigger = a request containing per_page=0 that receives a 500 (network.testing*.txt); requests to trigger = Sending lines up to and including that request;
time to trigger = trigger response timestamp - first request timestamp; pass rate = (2xx+5xx)/all responses (paper definition) over the first 500 responses (runs with fewer responses are blank);
requests/min = Sending lines / (last timestamp - first timestamp); preproc s = boundary_inject.py wall time recorded in inject_report.json (baseline: none).
Runs that stop at the first trigger have truncated counts; windowed pass rate needs runs that reach 500 responses (use case Pw for Pp).
Source: derived/results.csv (computed by scripts/make_table.py from raw network logs).
