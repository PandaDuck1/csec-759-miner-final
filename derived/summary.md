## Table 1. Per configuration (each row = runs of that case ID)

| case | runs | triggered | requests to trigger (each) | median req | time to trigger s (each) | median s | requests/min (mean) | 4xx share % (mean) | pass rate % first 100 resp (mean) | preproc s |
|---|---|---|---|---|---|---|---|---|---|---|
| Hbb | 6 | 0/6 | - | - | - | - | 231.6 | 0.0 | 100.0 | 0 |
| Hbp | 6 | 6/6 | 1, 3, 3, 1, 3, 6 | 3.0 | 0.036, 0.796, 0.757, 0.041, 0.831, 1.742 | 0.7765 | 148.9 | 0.0 | - | 0.025926 |
| Hbs | 6 | 6/6 | 4, 1, 1, 5, 1, 1 | 1.0 | 1.74, 0.036, 0.037, 1.684, 0.037, 0.06 | 0.0485 | 115.6 | 0.0 | - | 0 |
| Hbz | 6 | 0/6 | - | - | - | - | 234.4 | 0.0 | 100.0 | 0.026933 |
| Hcb | 6 | 0/6 | - | - | - | - | 225.9 | 0.0 | 100.0 | 0 |
| Hcbw | 4 | 0/4 | - | - | - | - | 220.0 | 0.0 | 100.0 | 0 |
| Hcp | 6 | 6/6 | 10, 1, 8, 2, 3, 3 | 3.0 | 4.708, 0.032, 2.524, 0.714, 0.828, 0.787 | 0.8075 | 112.9 | 0.0 | - | 0.049141 |
| Hcpw | 4 | 4/4 | 1, 3, 2, 1 | 1.5 | 0.061, 1.01, 0.769, 0.032 | 0.41500000000000004 | 99.4 | 0.0 | 100.0 | 0.049141 |
| Hcs | 6 | 6/6 | 1, 1, 2, 1, 1, 1 | 1.0 | 0.033, 0.042, 0.724, 0.032, 0.031, 0.077 | 0.037500000000000006 | 113.4 | 0.0 | - | 0 |
| Hcx | 5 | 5/5 | 15, 1, 6, 14, 5 | 6 | 8.437, 0.029, 2.911, 8.185, 2.268 | 2.911 | 100.4 | 0.0 | - | 0.024111 |
| Hcz | 6 | 0/6 | - | - | - | - | 131.8 | 0.0 | - | 0.024761 |
| Hkb | 6 | 0/6 | - | - | - | - | 13.9 | 46.7 | 45.0 | 0 |
| Hkp | 6 | 0/6 | - | - | - | - | 11.1 | 66.6 | 35.0 | 0.025194 |
| Pb | 1 | 0/1 | - | - | - | - | 98.7 | 46.7 | 54.0 | 0 |
| Pbw | 3 | 0/3 | - | - | - | - | 110.8 | 50.0 | 48.0 | 0 |
| Pp | 1 | 1/1 | 3 | 3 | 0.895 | 0.895 | 108.0 | 48.0 | - | 0.053202 |
| Ppw | 3 | 3/3 | 10, 6, 4 | 6 | 6.676, 3.291, 1.926 | 3.291 | 84.0 | 48.1 | 53.0 | 0.053202 |

## Table 2. Baseline vs prototype (primary, control, variant)

| family | baseline | prototype | trigger b -> p | median requests to trigger b -> p | median time s b -> p | verdict vs expectation |
|---|---|---|---|---|---|---|
| P primary | Pb | Pp | 0/1 -> 1/1 | - -> 3 | - -> 0.895 | see notes/prediction.md |

## Table 3. Regression: pass rate over the first 100 responses (tolerance = max(5 pp, baseline run-to-run range), A2 plan)

| comparison | baseline values | prototype values | delta of means (pp) | tolerance (pp) | within tolerance |
|---|---|---|---|---|---|

Definitions: trigger = a request containing per_page=0 that receives a 500 (network.testing*.txt); requests to trigger = Sending lines up to and including that request;
time to trigger = trigger response timestamp - first request timestamp; pass rate = (2xx+5xx)/all responses (paper definition) over the first 100 responses (runs with fewer responses are blank);
requests/min = Sending lines / (last timestamp - first timestamp); preproc s = boundary_inject.py wall time recorded in inject_report.json (baseline: none).
Runs that stop at the first trigger have truncated counts; windowed pass rate needs runs that reach 100 responses (use case Pw for Pp).
Source: derived/results.csv (computed by scripts/make_table.py from raw network logs).
