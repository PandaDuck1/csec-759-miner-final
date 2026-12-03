# Predictions and protocol

Written: FT10:04:53Z

Dry runs before this version (raw/dry/, BUDGET_H=0.05): 
- Pp dry1: TRIGGERED; 28 per_page values sent: -1 x7, 0 x6, 1 x7, 10 x8.
- Pb dry1: COMPLETED_NO_TRIGGER; 237 requests in the 3-minute budget; per_page values only 1 (x123) and 10 (x114).
- No dry runs for Cb, Cp, Vb, Vp, Pz, Pa, Pw.

## Protocol
- Target: GitLab CE 14.1.0, GET /api/v4/groups, authenticated, fresh GitLab volume created for A3 (group id 2 only), same instance for all runs.
- Baseline: unmodified MINER fork (restler_bin_atten), A2 grammar md5 2055446dde35c4f15d48fc60f3b4165c.
- Prototype: same engine, grammar and dictionary rewritten by src/boundary_inject.py (cases/Pp, Cp, Vp).
- Budget: 30 min per run for every configuration (BUDGET_H=0.5); the watcher stops a run about 15 s after the first trigger, or 60 s after "Done.".
- Repetitions: 3 independent runs per configuration, order from scripts/batch.sh (interleaved, then ablation, then window); MINER .pkl state deleted before every run (reset_log.txt).
- Trigger: a request containing per_page=0 that receives HTTP 500 in network.testing*.txt. Not triggered = not found within this budget, not impossible.
- Pass-rate window: first 100 responses. Pw = Pp grammar, early stop disabled, BUDGET_H=0.25.

## Oracle facts (raw/oracle/, authenticated curl, observed 2026-10-25, before the main runs)
per_page=0 -> 500; per_page=1 -> 200; per_page=-1 -> 200; page=0 -> 200; page=-1 -> 200; min_access_level=0 -> 400;
min_access_level=10 -> 200; per_page=0&min_access_level=1 -> 400; per_page=0&min_access_level=10 -> 500;
per_page=0&min_access_level=0 -> 400; statistics=true&min_access_level=10 -> 500 (Bug 3).
Consequences: per_page=0 only produces the 500 when min_access_level is a valid level (10 is in every dictionary) or absent; min_access_level=1 and 0 mask it with a 400.
Caveat: the grammar always sends statistics=true, so a 500 on a request with min_access_level=10 can also come from Bug 3. The trigger rule still requires per_page=0 in the request, but a per_page=0 500 is not attributed to Bug 4 alone in the fuzz logs; the attribution rests on the oracle (per_page=0 without statistics -> 500).

## Predictions
Per-request chance that a rendered request can trigger = P(per_page=0) x P(min_access_level gives no 400). Each candidate list is shuffled per call, so I treat values as drawn about uniformly.

| ID | Prediction | Reasoning |
|---|---|---|
| Pb | 0/3 trigger; per_page only 1 and 10 | dictionary [1,10] cannot render per_page=0 (A2 0/3; Pb dry run) |
| Pp | 3/3 trigger; median requests to trigger about 6 (chance per request about 1/8; P(no trigger in 20 requests) about 7%) | per_page list [1,10,0,-1] gives 1/4; min_access_level in {1,10} gives valid level 10 half of the time (min_access_level=1 -> 400) |
| Cb | 3/3 trigger; median about 4 requests (chance 1/4) | per_page {0,10}: 1/2; min_access_level {0,10}: 1/2 |
| Cp | 3/3 trigger; slightly MORE requests than Cb, median about 6 (chance 1/6) | per_page list [0,10,-1] dilutes 0 (1/3) while min_access_level is unchanged |
| Vb | 3/3 trigger; wide spread, median about 15 requests | per_page=0 is 1 of 9 values; min_access_level valid levels 10,20,30,40,50 = 5 of 9 (chance about 1/16); A2: 40, 23, 3 |
| Vp | 3/3 trigger; no systematic difference from Vb | per_page list equals the shared 9-value list; n=3 cannot separate them |
| Pz (ablation, inject -1 only) | 0/3 trigger | same custom-payload path, 0 never offered; if Pz triggers, the value 0 does not explain the effect |
| Pa (ablation, scoping off) | 3/3 trigger, but median requests higher than Pp (about 11, chance 1/16) and 4xx share clearly higher than Pp | min_access_level gets {1,10,0,-1}: three of four values give 400 |
| Pw vs Pb pass rate | within 5 percentage points | min_access_level distribution is identical; per_page=-1/page=-1 return 200 |
| Pa vs Pw pass rate | lower by more than 10 percentage points | more min_access_level 400s |
| Cost | preprocessing under 0.1 s; requests per minute of Pp (Pw) within 25 percent of Pb measured in this session | GitLab latency dominates; the dry-run rate (about 79 requests/min for Pb) differs from A2 (15-20), so only same-session comparisons are used |
| Expected weakness | Cp needs more requests than Cb; Pa is slower than Pp | boundary injection dilutes already-present values; scoping off adds masking 400s |