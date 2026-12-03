# CSEC 759 Final Project: Per-Parameter Boundary Injection for REST API Fuzzing

**Student:** Andy D'Angelo (ajd9252), individual project
**Report:** `report.pdf` (source: `report/final_report.tex`, `report/references.bib`)
**Prototype:** `src/boundary_inject.py` (v2). No MINER or RESTler file was modified.

## 0. What this is, in five lines

- **Problem.** RESTler and MINER draw every integer query parameter from one shared dictionary entry, `restler_fuzzable_int`. If it lacks `0`, the boundary value `per_page=0` is never sent. If `0` is added to the shared entry, it also goes to unrelated parameters, where HTTP 400 validation errors can mask the HTTP 500.
- **Method.** `boundary_inject.py` runs between `Restler compile` and `Restler fuzz`. It reads the Swagger spec, selects integer parameters by declared bounds or pagination-like names, derives a private candidate list for each, and rewrites the compiled grammar to use RESTler's existing `restler_custom_payload` primitive.
- **Target.** GitLab CE 14.1.0 (`gitlab/gitlab-ce:14.1.0-ce.0`), one instance, one project (id 2, `root/probe1`), authenticated as `root`.
- **Headline result (mixed).** Against a dictionary without `0`, the prototype triggers a 500 in 5/5 runs on each of two held-out endpoints where the baseline triggers in 0/5. It **matches, but does not beat**, MINER's stock dictionary `[0,1]`. On a synthetic stub it helps as the number of integer parameters grows (80/80 vs 76/80), and **hurts** when every parameter declares bounds (5/12 vs 11/12).
- **Not claimed.** Generalization beyond this one application and version; that the found 500s are new or exploitable; any result for MINER's attention-model path (budgets are too short to reach it).

## Quick start A: re-derive the final tables from the saved raw data (about 3 seconds, no Docker, Python 3.8+)

```bash
python3 -m unittest discover -s tests     # expect: Ran 34 tests ... OK
python3 scripts/analyze_heldout.py        # expect: wrote derived/heldout_results.csv (61 rows) and derived/heldout_summary.md
python3 scripts/analyze_scaling.py        # expect: wrote derived/scaling_results.csv (189 rows) and derived/scaling_summary.md
```

Run from the package root. The regenerated files should be identical to the ones shipped in `derived/`. `heldout_summary.md` holds Tables H1-H4 (effectiveness, values sent, cost, outcomes of all 61 runs) and `scaling_summary.md` holds the layout S and layout A tables (189 runs). Every number in the report comes from these files (Section 6). Re-running the experiments themselves needs Docker (Quick start B, Section 5).

## 1. Pilot (Assignment 3) versus final: how the two data sets are kept apart

The A3 pilot is the **development** evidence. The final study adds held-out endpoints, a stronger baseline, cost runs, root-cause validation and a scaling study. They are stored separately on purpose.

| | Pilot (A3) | Final |
|---|---|---|
| Question | Does the rewrite reach `per_page=0` on `GET /groups`? | Does it transfer to endpoints not used to design the rule, what does it cost, how does it scale, where does it fail? |
| Raw runs | `raw/pilot_a3/` (27 runs: Pb, Pp, Cb, Cp, Vb, Vp, Pz, Pa, Pw, 3 each) | `raw/runs/` (held-out, cost, scaling) |
| Derived tables | `derived/a3_pilot/` (A3 outputs, unchanged) | `derived/*.md`, `derived/*.csv` |
| Oracle and dry runs | `raw/oracle/`, `raw/dry/` | `raw/probes/`, `raw/validation/` |
| Host | i9-9900K, 32 GB | i9-11900H, 16 GB |

**Do not mix them.**
- Absolute request rates are not comparable across the two hosts. Compare rates only within one row of a table.
- `raw/runs/Pb_r1` and `raw/runs/Pp_r1` are **final-package** runs. They are *different runs* from the A3 `Pb_r1` and `Pp_r1`, which are in `raw/pilot_a3/`.
- The analysis scripts read only `raw/runs/` (Section 5.5). They do not read `raw/pilot_a3/`.

## 2. Headline results (details: `derived/`)

### 2.1 Held-out effectiveness (5 runs each, 15-minute budget, stop at first trigger)

| Case | Configuration | Triggered | Median requests to trigger |
|---|---|---|---|
| Hcb | commits, baseline dictionary `[1,10]` (no zero) | 0/5 | - |
| Hcs | commits, stock dictionary `[0,1]` | 5/5 | 1 |
| Hcp | commits, prototype on `[1,10]` | 5/5 | 3 |
| Hcz | commits, ablation (-1 only) | 5/5 (via negative `page` only) | 2 |
| Hcx | commits, prototype + int32 extremes (**post hoc, exploratory**) | 5/5 | 1 |
| Hbb | branches, baseline `[1,10]` | 0/5 | - |
| Hbs | branches, stock `[0,1]` | 5/5 | 1 |
| Hbp | branches, prototype | 5/5 | 3 |
| Hbz | branches, ablation (-1 only; -1 is harmless there) | 0/5 | - |
| Hkb / Hkp | projects control, baseline / prototype (declared bounds 10-50) | 0/5 / 0/5 | - |

The baseline `[1,10]` is a constructed failing configuration. **MINER's own default dictionary already contains `0`** (`restler_bin_atten/Compile/defaultDict.json`: `[0,1]`), so the stock-dictionary rows (Hcs, Hbs) are the strong baseline, and the prototype only matches them on these two-parameter endpoints. Repetitions measure run-to-run variation, not independent coverage.

### 2.2 Validated root causes (`raw/validation/exceptions.txt`)

| Id | Endpoint | Exception and location | Log entries |
|---|---|---|---|
| C1 | commits | `ArgumentError` "invalid Repository#log limit: 0", `lib/gitlab/git/repository.rb:349` | 884 |
| C2 | commits | `ArgumentError` "attempt to take negative size", `lib/api/commits.rb:74` | 660 |
| C3 | commits | `RangeError` integer too big/small for `int`, `lib/gitlab/gitaly_client/commit_service.rb:341` | 78 |
| C4 | branches | `Kaminari::ZeroPerPageOperation`, `lib/gitlab/pagination/offset_pagination.rb:59` | 480 |

Log entries count server log lines (fuzzing plus curl reproductions), not distinct inputs. Four root causes are not four independent vulnerabilities. Reachability: stock `[0,1]` reaches C1, C2, C4; the prototype reaches C1, C2, C4; C3 was reached only with the int32 extremes option (Hcx, post hoc; no "stock + extremes" baseline was run).

### 2.3 Cost (non-stopping runs)

| Family | Comparison | Requests/min | Note |
|---|---|---|---|
| `/groups` (pilot, A3 host) | Pb to Pw | 83.5 to 64.8 | -22% (allowance 25%) |
| `/groups` (final host) | Pbw to Ppw | 110.8 to 84.0 | -24.2%; pass rate over first 100 responses 48% to 53% |
| commits | Hcbw to Hcpw | 214.8 to 95.9 | -55.4%, **exceeds the 25% allowance**; prototype runs returned 43% 5xx |
| branches | Hbb to Hbz | 241.7 to 237.2 | candidates alone do not slow the fuzzer; neither run triggers |
| projects control | Hkb to Hkp | 4xx share 50.1% to 65.0% | no bug found; invalid values were sent |

The commits slowdown is consistent with server-side handling of the 500s the prototype provokes, but this was not isolated by a stock-dictionary cost control. Preprocessing took about 0.03-0.05 s per case.

### 2.4 Scaling study on the stub server (`derived/scaling_summary.md`)

Planted defect: target parameter `= 0` with every other parameter valid; any invalid value returns HTTP 400 (masking). 189 runs, 3-minute budget.
- **Layout S** (only the target is bounded, so the rule selects only it; 5 runs per cell, n = 1, 3, 6, 12 parameters by k = 2, 4, 8, 16 values): prototype 80/80, baseline-with-0 76/80 (all four misses at n=12, k=2). The baseline needs about 1.6-8x more median requests at n=6 and about 4-9x more at n=12; parity at n of 1-3, and the prototype is slower at n=1.
- **Layout A** (all n parameters bounded, so the rule selects all of them; 3 runs per cell, 4 cells): prototype 5/12, baseline 11/12. Scoping only helps when selection is accurate.
- The stub is a designed model. It shows behaviour over the tested (n, k) range only, not behaviour of real servers.

## 3. Definitions used throughout

- **Trigger:** a request that receives HTTP 500 and matches the family's regular expression in `cases/heldout/triggers.csv` (Hc: `per_page=0`, `page=0`, `page=-<n>`, or a 10+ digit value; Hb: `per_page=0`; Hk: any `min_access_level`; scaling: `<target>=0`). The pilot family (P, C, V) uses `per_page=0` returning 500 only (`scripts/make_table.py`). **Do not mix the two trigger definitions.**
- **Requests to trigger:** `Sending` lines up to and including the triggering request in `network.testing*.txt`. **Time to trigger:** trigger response timestamp minus first request timestamp.
- **Pass rate:** share of 2xx and 5xx responses in a fixed window, as defined in the MINER paper.
- **Outcome labels** (per run, `outcome.txt`): `TRIGGERED`, `COMPLETED_NO_TRIGGER` (engine printed `Done.`), `KILLED_OR_INCOMPLETE`. Failed and killed runs are kept.
- **Not triggered means not found within the budget**, never proof of absence.
- **Budgets:** pilot 30 min (pass-rate window runs 15 min); held-out effectiveness 15 min (Hk 6 min); cost 10 min without early stop; scaling 3 min; smoke 1 min (`*_rsmoke`). The runner adds a 300 s margin before `timeout` applies.
- **Repetition ids:** `<case>_r<rep>`. MINER exposes no seed, so runs are identified by id and UTC start time (`derived/*results.csv`).
- **Counting rule:** independent targets, test inputs, validated root causes and repeated runs are reported separately. Five runs of one endpoint remain one endpoint.

## 4. Case index and data origins

| Family | Origin | Role |
|---|---|---|
| `GET /groups` (P, C, V) | real GitLab; spec reproduces MINER paper Bug 3 and Bug 4 | development |
| `.../repository/commits` (Hc) | real GitLab; **hand-authored** spec written after probing | held-out |
| `.../repository/branches` (Hb) | real GitLab; hand-authored spec | held-out |
| `GET /projects` (Hk) | real GitLab; hand-authored spec; bounds 10-50 are my declaration | control |
| stub server (S, A) | synthetic, 65 generated cases | mechanism and scaling |

Index files: `cases/case_index.csv` (pilot: Pb, Pp, Cb, Cp, Vb, Vp, Pz, Pa, Pw), `cases/heldout/case_index.csv` (Hcb, Hcs, Hcp, Hcz, Hcx, Hbb, Hbs, Hbp, Hbz, Hkb, Hkp; cost runs Pbw, Ppw, Hcbw, Hcpw), `cases/scaling/` (cases named `S|A n<N> k<K> <z|p|b>`: layout, parameter count, dictionary values; z = baseline with 0 in the shared dictionary, p = prototype, b = baseline without 0, sanity only). Dictionaries: `cases/dictP.json` `[1,10]` (no zero), `cases/dictS.json` `[0,1]` (stock), `dictC.json`, `dictV.json` (pilot).

## 5. Set-up and reproduction (Quick start B: re-run the experiments)

### 5.1 Requirements
- A host that runs Docker (Docker Desktop with WSL 2 was used). GitLab 14.1 needs about 4 GB RAM (`mem_limit: 4g`, `cpus: 2`). Keep at least 10 GB free disk; `master_batch.sh` stops by itself below 2000 MB.
- Python 3.8+ and `pip install pyyaml` for the offline tests. The miner image already contains Python 3.8.10, the .NET 5.0 runtime, MINER's pinned requirements and `pyyaml==6.0.1`.
- Ports: GitLab on host port 8929 (`external_url 'http://gitlab.local:8929'`). The miner container reaches it as `http://gitlab.local:8929`. The SSH port mapping was removed (Windows refused to bind it); SSH is not used.
- The MINER source tree must be in `environment/miner-docker-setup/miner-docker/MINER/` before building the image (the Dockerfile copies it to `/home/MINER`). Snapshot, checksum and image ids: `environment/VERSIONS.md`.

### 5.2 Environment and versions

| Item | Value |
|---|---|
| Target | GitLab CE `14.1.0-ce.0`, image digest `9335d018833e497a039397dd0ccbfb14598106e12abd213d4af5cec70d9f2f6c` |
| Baseline | MINER GitHub snapshot (`puppet-meteor/MINER`), tree sha256 `90dee01633a095f1ae82f842ddf5938773fae21730bfc448721081f08965e601`, 261 files, no commit id recoverable; RESTler 7.3.0 |
| Miner image | `sha256:154d88a23db94bfd417594f4740015d7e6a1762a8749954ac3a25b6df7b0a600`, the image built for A3 and reused unchanged for the final runs (the A2 image was `sha256:e5a2b1cf...d33c3`). Confirm with `docker image ls --digests` before submitting |
| Runtime | Python 3.8.10, .NET 5.0 runtime; full `pip freeze` in `raw/env/container_pip_freeze.txt` if present |
| Pilot host | Intel i9-9900K, 32 GB RAM, Windows 10, Docker Engine 29.8.0 (see `environment/VERSIONS.md`) |
| Final host | device `JoeZawinul`, Intel i9-11900H @ 2.50 GHz, 15.7 GB usable RAM, Windows 10.0.26300.9974 with Docker Desktop and WSL 2 |
| Final host tools (captured 2026-12-02, after the runs) | Docker client 29.8.0 (API 1.56, go1.26.8, commit 88096ef, built 2026-09-03, context `desktop-linux`); Docker Desktop 4.91.0 (239619) with Engine 29.8.0 (API 1.56, minimum 1.40, go1.26.8, commit 3ce5872, linux/amd64, experimental false), containerd v2.3.4, runc 1.4.3, docker-init 0.19.0; Docker Compose v5.5.1; WSL 2.3.24.0, kernel 5.15.153.1-2, WSLg 1.0.65, MSRDC 1.2.5620, Direct3D 1.611.1-81528511, DXCore 10.0.26100.1-240331-1435. |

`environment/host_snapshot.txt` and `environment/image_digests.txt` are **Assignment 2 snapshots** kept for history. They do not describe the final runs.

### 5.3 Start GitLab and the miner container
```bash
cd environment
docker compose up -d            # builds the miner image on first use; GitLab needs 5-10 minutes on first boot
docker compose ps               # gitlab must show (healthy)
curl -s http://localhost:8929/-/health
```
Containers are named `a3-gitlab` and `a3-miner` (names kept from Assignment 3). The host folder `environment/workdir` is mounted in the miner container at `/home/MINER/workdir/run`; `environment/swagger` is mounted read-only at `/home/MINER/workdir/swagger`. Everything below marked "in the miner container" starts with:
```bash
docker exec -it a3-miner bash
cd /home/MINER/workdir/run
```

### 5.4 Create the test project and the API token
1. **Project.** The held-out specs and trigger definitions hard-code project id 2 (`/api/v4/projects/2/repository/commits`, `.../branches`). The project used is `root/probe1`, with id 2 on this instance. If yours gets another id, edit `cases/heldout/specs/*.yaml` and `cases/heldout/commits_full/spec.yaml` before compiling. **[TODO: state exactly how project 2 was created (web UI or API) and how many commits and branches it has.]**
2. **Token.** Create a throwaway personal access token (api scope) from the host. It is never committed:
```bash
docker exec -it a3-gitlab gitlab-rails runner "u = User.find_by_username('root'); tok = SecureRandom.hex(10); t = u.personal_access_tokens.create(scopes: [:api], name: 'final-throwaway', expires_at: 30.days.from_now); t.set_token(tok); t.save!; puts tok"
```
This takes about a minute; the token is the last line printed.
3. **Export it** in the miner shell that later starts the batches (background `nohup` jobs inherit it):
```bash
export GITLAB_TOKEN=<the printed token>
export B=http://gitlab.local:8929/api/v4        # /api/v4 is already part of it
curl -s -H "PRIVATE-TOKEN: $GITLAB_TOKEN" $B/version        # expect {"version":"14.1.0",...}
curl -s -o /dev/null -w '%{http_code}\n' -H "PRIVATE-TOKEN: $GITLAB_TOKEN" $B/projects/2     # expect 200
```
`scripts/run_case.sh` repeats the version check before every run and exits if `GITLAB_TOKEN` is unset. RESTler gets the credential through `scripts/token_refresh.sh`. A wrong or expired token shows up as a block of 401s in `network.testing*.txt`.

### 5.5 Install the project files and run the offline checks
Copy `src/`, `scripts/`, `tests/`, `cases/` and `stub/` into `environment/workdir` (mounted at `/home/MINER/workdir/run`), keeping the folder names. Do not edit a script while a batch that uses it is running.

Offline checks (seconds, no Docker needed):
```bash
python3 -m unittest discover -s tests          # expect: Ran 34 tests ... OK  (13 pilot + 13 v2 + 8 scaling)
bash scripts/make_cases.sh                     # rebuilds the pilot cases; Pp must print: per_page YES ['1','10','0','-1']
bash scripts/derive_checks.sh                  # md5 of every pilot case file must be OK (cases/common/case_md5sums.txt)
python3 scripts/analyze_heldout.py             # derived/heldout_results.csv, heldout_summary.md
python3 scripts/analyze_scaling.py             # derived/scaling_results.csv, scaling_summary.md
python3 scripts/make_table.py                  # derived/results.csv, summary.md (primary family, FINAL runs only)
```
**Important.** All analysers read `raw/runs/` (or `runs/` if `raw/` does not exist). **They do not read `raw/pilot_a3/`.**
- `derived/heldout_summary.md` and `derived/scaling_summary.md` are the authoritative final tables.
- `derived/summary.md` and `derived/results.csv` cover only the primary family in `raw/runs/` (Pb_r1, Pp_r1, Pbw, Ppw). `make_table.py` does not exclude smoke runs, so for Hc, Hb and Hk its counts differ from `heldout_summary.md` (and it uses the older trigger definition). **Use `heldout_summary.md` for Hc, Hb and Hk.**
- The pilot tables are the unchanged A3 outputs in `derived/a3_pilot/`. To recompute them, run the A3 package's own `scripts/make_table.py` against the same 27 run folders (now in `raw/pilot_a3/`).
- Batches write to `runs/`; copy finished runs across (`cp -rn runs/* raw/runs/`) before analysing. Smoke runs (`*_rsmoke`) are excluded by `analyze_heldout.py`, and `*_incomplete_*` folders are ignored.

### 5.6 Independent oracle (no fuzzer involved)
```bash
bash scripts/oracle_probe.sh                   # writes raw/oracle/auth_*.txt
```
Expected on this GitLab: `/groups` with `per_page=0` gives 500, `per_page=1` gives 200, `min_access_level=0` gives 400. The held-out probes are in `raw/probes/` (`probe_pagination_*.txt`, `probe_nonpagination.txt`). These curl results, not the fuzzer, define the expected behaviour. Pilot oracle output is in `raw/oracle/`.

### 5.7 Pilot re-run, primary family (about 4-5 hours)
```bash
BUDGET_H=0.05 scripts/batch.sh dry                          # 2 dry runs; then move runs/*_rdry1 to raw/dry/
grep -o 'per_page=[^&]*' runs/Pp_rdry1/Fuzz/RestlerResults/experiment*/logs/network.testing*.txt | sort | uniq -c    # must show 0 and -1
scripts/batch.sh interleaved                                 # Pb Pp Cb Cp Vb Vp x 3 (about 1.5 h; Pb never triggers)
scripts/batch.sh ablation                                    # Pz (1.5 h), Pa (short)
STOP_ON_TRIGGER=0 BUDGET_H=0.25 scripts/batch.sh window      # Pw pass-rate window (45 min)
```
A re-run writes new run folders to `runs/`. Keep them out of `raw/pilot_a3/` so the archived pilot stays untouched.

### 5.8 Held-out experiments (about 7 hours; run serially, one batch at a time)
```bash
bash scripts/compile_heldout.sh              # compiles the 3 specs; expect integer primitives Hc 2, Hb 2, Hk 1
python3 scripts/make_heldout_cases.py        # expect "selected 2/2" for Hcp Hcz Hcx Hbp Hbz and "1/1" for Hkp
cat cases/Hcp/grammar.diff                   # only the per_page / page value lines may differ
bash scripts/master_batch.sh smoke           # 15 one-minute runs (about 30 min); Hcs/Hcp/Hbs/Hbp must trigger, Hcb/Hbb/Hkb must not
nohup bash -c "bash scripts/master_batch.sh tier1; bash scripts/master_batch.sh cost; bash scripts/master_batch.sh tier2" > runs/master.out 2>&1 &
bash scripts/master_batch.sh status          # progress at any time; resumable (finished runs are skipped)
```
To stop by hand: `pkill -f master_batch.sh`, then `pkill -f run_case.sh`, then `pkill -TERM -f restler_bin_atten; sleep 10; pkill -KILL -f restler_bin_atten`; move the unfinished run folder to `runs/_aborted/` and restart the same command. Only one RESTler/MINER job may run at a time because MINER's state files are shared.

### 5.9 Scaling study on the stub server (about 3 hours; do not run next to a GitLab batch)
```bash
python3 scripts/gen_scaling.py && bash scripts/compile_scaling.sh        # synthetic specs, stub configs, dictionaries
python3 scripts/make_scaling_cases.py                                    # expect "built 65 scaling cases"
bash scripts/run_scaling.sh smoke                                        # 3 runs; z and p must trigger, b must not
REPS=5 nohup bash scripts/run_scaling.sh grid > runs/scaling.out 2>&1 &  # layout S, 4 x 4 grid, about 165 runs
REPS=3 nohup bash scripts/run_scaling.sh gridA > runs/scalingA.out 2>&1 &   # layout A (start after the first grid has finished)
bash scripts/run_scaling.sh status
```
The stub (`stub/stub_server.py`, port 8099) is started and stopped by the runner. Repetitions run in order, so stopping after a complete repetition leaves a balanced data set.

### 5.10 Root-cause validation (after all GitLab batches have finished)
GitLab's Rails logs stop when the log rotates while Puma keeps the old file handle (this happened here at 01:02 UTC on 2026-11-23). Restart Puma first, wait for the API, then reproduce each 500 with curl and read the exception:
```bash
docker exec a3-gitlab gitlab-ctl restart puma
until [ "$(curl -s -o /dev/null -w '%{http_code}' -H "PRIVATE-TOKEN: $GITLAB_TOKEN" $B/projects/2)" = 200 ]; do sleep 10; done
for q in "per_page=0" "page=0" "page=-1" "per_page=-1&page=1" "per_page=-1&page=10" "per_page=10&page=0" "per_page=2147483647" "per_page=2147483648" "page=2147483647" "page=2147483648" "page=-2147483648"; do
  printf 'commits %-24s ' "$q"; curl -s -o /dev/null -w '%{http_code}\n' -H "PRIVATE-TOKEN: $GITLAB_TOKEN" "$B/projects/2/repository/commits?$q"; done
```
Then, inside `docker exec -it a3-gitlab bash`:
```bash
grep '"status":500' /var/log/gitlab/gitlab-rails/api_json.log | grep -o '"path":"[^"]*","params":\[[^]]*\]\|"exception.message":"[^"]*"'
grep -o '"exception.class":"[^"]*","exception.message":"[^"]*","exception.backtrace":\["[^"]*"' /var/log/gitlab/gitlab-rails/exceptions_json.log | sed 's/[0-9]\{6,\}/N/g' | sort | uniq -c
```
The saved result is `raw/validation/exceptions.txt`.

### 5.11 Known set-up problems
- **A run never ends.** Use the timeout with `--kill-after=15s` (already in `run_case.sh` and `run_stub_case.sh`).
- **404 or empty answers from curl.** `$B` already ends in `/api/v4`; do not add it again.
- **Analysis tables are empty.** The analysers read `raw/runs/` when it exists; copy runs there. Smoke runs are excluded on purpose.
- **GitLab logs are empty after hours of running.** Log rotation; restart Puma (5.10).
- **PowerShell mangles quotes in `docker exec ... grep`.** Open a shell inside the container and run the command there.
- **`docker compose up` fails on port 2289.** The SSH mapping was removed; if it came back, delete the line.

## 6. Where each report claim comes from

| Report item | Evidence |
|---|---|
| Pilot table (Pb ... Pw) | `raw/pilot_a3/`, `derived/a3_pilot/results.csv`, A3 report |
| Pilot oracle facts | `raw/oracle/`, `notes/prediction.md` |
| Held-out effectiveness table | `derived/heldout_summary.md` (H1), `derived/heldout_results.csv`, `raw/runs/H*` |
| Values actually sent (mechanism) | `derived/heldout_summary.md` (H2), `cases/<ID>/grammar.diff`, `cases/<ID>/inject_report.json` |
| Root causes | `raw/validation/exceptions.txt`, `raw/probes/` |
| Cost table | `derived/heldout_summary.md` (H3) and `derived/summary.md` (Pbw, Ppw rows) |
| Scaling tables and figure | `derived/scaling_summary.md`, `derived/scaling_results.csv` |
| Sampling-probability equations | analytic tables in `derived/scaling_summary.md` |

## 7. One run folder
```
<case>_r<rep>/
  meta.txt, outcome.txt, ending.txt, detect_out.txt, stderr.txt   run metadata, outcome label, how it ended, trigger-watcher output
  Fuzz/RestlerResults/experiment<N>/logs/network.testing*.txt     every request and response (source of truth for all counts)
  Fuzz/RestlerResults/experiment<N>/bug_buckets/                  the engine's own 5xx buckets (not used in the analysis)
  grammar.py, dict.json                                           copied inputs: what the engine actually ran
```
The exact file set can vary slightly by script version; the network log is the file every analysis reads.

## 8. Package map
```
README.md                         this file
report.pdf, report/               written report (final_report.tex, references.bib)
src/boundary_inject.py            the prototype (v2, 458 lines)
tests/                            test_boundary_inject.py (13), test_boundary_inject_v2.py (13), test_scaling.py (8)
cases/                            pilot cases, dictP/S/C/V.json, heldout/ (specs, triggers.csv, case_index.csv, commits_full/), scaling/ (specs, stub configs, dictionaries), <ID>/ (generated inputs, grammar.diff, inject_report.json)
stub/stub_server.py               local stub REST server for the scaling study
scripts/                          run_case.sh run_stub_case.sh master_batch.sh run_scaling.sh make_heldout_cases.py make_scaling_cases.py gen_scaling.py compile_heldout.sh compile_scaling.sh analyze_heldout.py analyze_scaling.py make_table.py detect_bug_trigger.py trigger_env.py derive_checks.sh oracle_probe.sh probe_boundaries.sh status_by_params.py token_refresh.sh batch.sh make_cases.sh
environment/                      docker-compose.yml, Dockerfile, VERSIONS.md, swagger/, workdir/ (mounted in the miner container)
raw/runs/                         final-study run folders (held-out, cost, scaling); failed, killed and smoke runs kept
raw/pilot_a3/                     the 27 archived A3 pilot runs
raw/oracle/, raw/dry/             pilot oracle probes and dry runs
raw/probes/, raw/validation/      held-out probes and root-cause validation
derived/                          final tables and CSVs, regenerated from raw/runs/ by the analysis scripts
derived/a3_pilot/                 unchanged A3 pilot outputs
notes/                            prediction.md (written before the pilot runs), log.md, contributions.md, ai-use.md
```

## 9. Attribution and contributions

- **Reused, unmodified:** the MINER and RESTler engine, compiler and bundled dictionaries (`environment/.../MINER/`).
- **Reused and adapted:** the A2 harness (`run_case.sh`, `batch.sh`, `make_table.py`, `derive_checks.sh`).
- **Written for this project:** `src/boundary_inject.py`, `tests/`, `stub/stub_server.py`, `make_cases.sh`, `oracle_probe.sh`, `probe_boundaries.sh`, `status_by_params.py`, the held-out and scaling case generators, runners and analysers.
- **Version control:** none of the assignments, including this project, used GitHub or any other version control during development. There is no git history for the project's own code; versions are identified by file checksums (`cases/common/case_md5sums.txt`, `cases/heldout/case_md5sums.txt`, `environment/VERSIONS.md`) and by run ids and UTC start times. The MINER snapshot was downloaded from GitHub as a zip with no `.git` directory, so its commit id is not recoverable.
- **Contributions:** individual project; all design, experiments and analysis by Andy D'Angelo except as stated in `notes/ai-use.md`. See `notes/contributions.md` (file and run references).
- **AI assistance:** Claude (Anthropic) assisted with code and scripts, error fixing, file organization, result analysis and report wording; ChatGPT assisted with setup troubleshooting and formatting. Details are in `notes/ai-use.md`. **[TODO: add how generated code was verified, e.g. unit tests, the curl oracle, re-checking each report table against `derived/`.]**

## 10. Disclosures, modifications and deviations

- **Baseline construction.** The no-zero dictionary `[1,10]` is a constructed failing configuration. MINER's default dictionary already contains `0`.
- **Specs authored after probing.** The three held-out specs (`cases/heldout/specs/`) are single-endpoint, hand-authored OpenAPI 2.0 files written after probing showed which parameters fail. The endpoints were held out from the A3 tuning of the rule, not from my knowledge of GitLab.
- **Held-out parameter names are all `per_page` or `page`.** The name-based branch of the selection rule is therefore not independently tested.
- **Hk bounds** (`minimum: 10`, `maximum: 50` for `min_access_level`) are my declaration and were not verified against the GitLab 14.1 documentation.
- **`scripts/run_case.sh` was modified after the smoke test** (`timeout --kill-after=15s`, and `stop_engine()` rewritten as TERM, sleep 10, KILL) because one smoke run did not end. Tier 1, cost and tier 2 ran with the modified file; the stub runner has the same change. Outcome labels do not depend on exit status.
- **One run was aborted and repeated** (`Hcb_r4`, stopped by hand and rerun); the aborted folder is in `runs/_aborted/`.
- **One scaling run has an implausible time-to-trigger** (`Sn12k4z_r4`: 870 s with 48 requests, beyond the budget plus margin). Request count is the primary metric; medians are unaffected.
- **Hcx (int32 extremes) was run after the commits results were known** and is exploratory. No "stock dictionary + extremes" baseline was run.
- **The stub is a designed model.** Layout S encodes the assumption that selection picks the right parameter; layout A tests the opposite assumption.
- **Body-integer rewriting was tested only on a synthetic grammar**; no compiled real grammar here has a body integer.
- **500 grouping.** The same `per_page=0` 500 on 14 endpoints in an earlier probe is probably one Kaminari cause but is validated only for branches.
- **Bug attribution on `/groups`.** The grammar always sends `statistics=true` and `min_access_level=10`, so triggers also match the conditions of MINER paper Bug 3. I attribute them to `per_page=0` because the oracle shows `per_page=0&min_access_level=10` fails without `statistics`, all 384 such requests across 27 runs returned 500, and only 22 of 3,703 baseline requests with `min_access_level=10` returned 500 without `per_page=0`.
- **Log rotation.** GitLab's Rails logs stopped after a rotation at 01:02 UTC on 2026-11-23 and were restored by restarting Puma; validation used the restored logs.
- **Environment records.** `environment/host_snapshot.txt` and `image_digests.txt` are A2-era snapshots. Container names `a3-gitlab` and `a3-miner` are kept from Assignment 3; they are names only.

## 11. Known limitations

- One application, one GitLab version, one project; integer pagination parameters dominate the real evidence (two integer parameters per endpoint), which is the region where the scaling study shows parity at best.
- Five repetitions are run-to-run variation of one endpoint family each, not independent samples. No significance tests are claimed.
- No configurable seed in this MINER fork.
- Budgets are short (15 minutes for effectiveness) and never activate MINER's attention-model retraining, so results concern the dictionary-driven path.
- The selection rule over-selects when every parameter has declared bounds (layout A). Injecting one boundary per request while holding the others valid is the obvious fix and is not implemented.
- None of the other REST fuzzers (Morest, RESTest, Schemathesis, EvoMaster) were run; the comparison is confined to RESTler/MINER's dictionary mechanism.

## 12. Timeline (UTC)

Pilot (A3) runs: 2026-10-25, about 14:05Z to 17:58Z (see `notes/log.md` and `raw/pilot_a3/batch_log.txt` if present). Held-out smoke 2026-11-23 02:05Z, tier 1 from 02:33Z, cost 05:36Z-07:37Z, tier 2 07:51Z-09:54Z. Scaling smoke 13:52Z, grids on the afternoon of 2026-11-23 (local time). Exact start and end times per run are in `derived/*results.csv`.