# Contributions (individual submission: Andy D'Angelo, ajd9252)

I did the technical work myself; AI assistance is described in `notes/ai-use.md`. Timestamps are UTC from `notes/log.md`, run folders and file names.

| Work | What I did | Evidence pointer |
|---|---|---|
| Environment | brought up GitLab CE 14.1.0 and the miner container (stack reused from A1/A2/A3, containers named `a3-*`); created the test project `root/probe1` (id 2) and a throwaway API token.| `environment/`, README §5.2-5.4 |
| Pilot (A3) | built and ran the 27-run `/groups` pilot (Pb, Pp, Cb, Cp, Vb, Vp, Pz, Pa, Pw, three runs each), 2026-10-25 about 14:05Z to 17:58Z; wrote the predictions before the main runs and updated them after the oracle probes | `raw/pilot_a3/`, `derived/a3_pilot/`, `notes/prediction.md`, `notes/log.md` |
| Prototype | `src/boundary_inject.py` (v2): selection rule, candidate derivation, tag-unique grammar rewrite, rule variants (`scoped`, `all`, `off`, `bounds`, `name`, `path`), JSON-body and path-integer handling, optional int32 extremes. Initial versions drafted with AI help; I ran, debugged and checked it against unit tests, the curl oracle and per-case `grammar.diff` files | `src/boundary_inject.py`, `cases/*/grammar.diff`, `cases/*/inject_report.json` |
| Tests | 34 offline unit tests (13 pilot, 13 extended, 8 scaling); all pass | `tests/` |
| Held-out probing | probed pagination and non-pagination parameters on 14 GitLab endpoints with authenticated curl (2026-11-22T20:33:54Z) to decide which endpoints to hold out | `raw/probes/`, `scripts/probe_boundaries.sh` |
| Held-out specs and cases | hand-authored three single-endpoint specs **after** probing (Hc commits, Hb branches, Hk projects control); defined the family trigger patterns; generated cases Hcb, Hcs, Hcp, Hcz, Hcx, Hbb, Hbs, Hbp, Hbz, Hkb, Hkp. Hk bounds (10-50) are my declaration, not checked against GitLab docs | `cases/heldout/specs/`, `cases/heldout/triggers.csv`, `cases/heldout/case_index.csv`, `scripts/make_heldout_cases.py` |
| Stock-dictionary baseline | added MINER's default dictionary `[0,1]` as the "just edit the dictionary" alternative | `cases/dictS.json`, cases Hcs and Hbs |
| Held-out experiment | ran smoke (2026-11-23 02:05Z), tier 1 (from 02:33Z), cost (05:36Z-07:37Z) and tier 2 (07:51Z-09:54Z) serially with `master_batch.sh`; aborted and repeated one run (`Hcb_r4`); ran the exploratory int32 case Hcx after the commits results were known (disclosed) | `raw/runs/`, `runs/_aborted/`, `derived/heldout_results.csv` |
| Run harness | adapted the A2 harness (`run_case.sh`, `batch.sh`, `make_table.py`, `derive_checks.sh`); added `master_batch.sh`, the held-out analyser and the `--kill-after` timeout fix after one smoke run did not end. Drafted with AI help; debugged by me | `scripts/` |
| Scaling study | designed the planted-defect model and layouts S and A; wrote the stub server, spec generator, case builder, runner and analyser; ran 189 stub runs on 2026-11-23. Drafted with AI help | `stub/stub_server.py`, `scripts/gen_scaling.py`, `scripts/make_scaling_cases.py`, `scripts/run_scaling.sh`, `scripts/analyze_scaling.py`, `derived/scaling_summary.md` |
| Root-cause validation | restarted Puma after the Rails logs stopped at a rotation (01:02Z, 2026-11-23); reproduced every counted 500 with curl and read the server-side exception for each of four root causes | `raw/validation/exceptions.txt`, README §5.10 |
| Analysis | ran the analysers and checked the trigger requests, values sent and exception causes by hand; reported the mixed findings (prototype matches the stock dictionary; layout A fails) as measured | `derived/`, report §5-6 |
| Report | final report and its LaTeX source. Structure, LaTeX and wording drafted with Claude from my package; I checked every number against `derived/` and `raw/` | `report.pdf`, `report/final_report.tex`, `report/references.bib` |

## What I did not do

- I did not modify any MINER or RESTler file.
- No version control was used for any assignment or for this project.
- I did not run Morest, RESTest, Schemathesis or EvoMaster.