#!/usr/bin/env python3
"""Held-out / cost analysis.  Raw network logs are the source of truth.

  python3 scripts/analyze_heldout.py [--window 100] [--include-smoke]

Reads  raw/runs/*_r*  (or runs/*_r* if raw/ does not exist), cases/heldout/case_index.csv and
cases/heldout/triggers.csv.  Writes derived/heldout_results.csv (one row per run) and
derived/heldout_summary.md (tables).  Definitions (also stated in the report):
  trigger            first request to the family's endpoint whose query matches the family's trigger
                     regex (triggers.csv) and whose response is HTTP 500
  requests to trigger  'Sending' lines up to and including the triggering request
  time to trigger    response timestamp of the trigger minus the first request timestamp
  causes             boundary (param=value) pairs matched by the trigger regex in requests that got a 500, plus
                     'other:<query>' for any 500 that did not match (before curl validation)
  req/min            requests sent / (last log timestamp - first request timestamp); only meaningful for runs
                     that were NOT stopped on trigger (cost runs, names ending in 'w')
  4xx share, pass rate (2xx+5xx)/all responses over the first K responses (paper definition)
Runs whose directory name contains 'smoke' or 'incomplete' are ignored unless --include-smoke."""
import csv, glob, json, os, re, statistics, sys
from datetime import datetime

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
RUNS = os.path.join(ROOT, 'raw', 'runs') if os.path.isdir(os.path.join(ROOT, 'raw', 'runs')) else os.path.join(ROOT, 'runs')
OUT = os.path.join(ROOT, 'derived'); os.makedirs(OUT, exist_ok=True)
WINDOW = int(sys.argv[sys.argv.index('--window') + 1]) if '--window' in sys.argv else 100
INCLUDE_SMOKE = '--include-smoke' in sys.argv

LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+): (Sending|Received): '(.*)")
STATUS = re.compile(r"HTTP/1\.1 (\d{3})")
QP = re.compile(r"[?&]([A-Za-z_]+)=([^&\s\\']*)")
T = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M:%S.%f")
U = lambda s: datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


def read(p, default=''):
    try:
        return open(p).read().strip()
    except OSError:
        return default


def load_csv(rel):
    p = os.path.join(ROOT, rel)
    return list(csv.DictReader(open(p))) if os.path.exists(p) else []


INDEX = {r['ID']: r for r in load_csv('cases/heldout/case_index.csv')}
TRIG = {r['family']: r for r in load_csv('cases/heldout/triggers.csv')}


def case_of(run_case):
    """Cost runs are named <case>w and use the grammar of <case>."""
    if run_case in INDEX:
        return run_case, False
    if run_case.endswith('w') and run_case[:-1] in INDEX:
        return run_case[:-1], True
    return run_case, run_case.endswith('w')


def analyse(net, fam):
    trig_ep = TRIG[fam]['endpoint'] if fam in TRIG else None
    trig_re = re.compile(TRIG[fam]['regex']) if fam in TRIG else None
    first = last_ts = trig = None
    sent = to_trig = nrecv = 0
    last_send = ''
    codes = {'2xx': 0, '4xx': 0, '5xx': 0, 'other': 0}
    win = dict(codes)
    census = {}                                   # param -> {value: count}
    causes = {}                                   # 'param=value' -> count of 500 responses
    with open(net, errors='replace') as f:
        for line in f:
            m = LINE.match(line)
            if not m:
                continue
            ts, kind, rest = m.groups(); last_ts = ts
            if kind == 'Sending':
                sent += 1; last_send = rest; first = first or ts
                for k, v in QP.findall(rest.split(' HTTP/')[0]):
                    census.setdefault(k, {}); census[k][v] = census[k].get(v, 0) + 1
            else:
                s = STATUS.search(rest)
                if not s:
                    continue
                nrecv += 1
                c = s.group(1)[0] + 'xx'; c = c if c in codes else 'other'
                codes[c] += 1
                if nrecv <= WINDOW:
                    win[c] += 1
                if s.group(1) == '500':
                    reqline = last_send.split(' HTTP/')[0]
                    hits = [m.group(0).lstrip('?&') for m in trig_re.finditer(reqline)] if (trig_re and trig_ep and trig_ep in reqline) else []
                    for c_ in (hits or ['other:' + reqline.split('?', 1)[-1][:80]]):
                        causes[c_] = causes.get(c_, 0) + 1
                    if trig is None and hits:
                        trig, to_trig = ts, sent
    return first, trig, to_trig, sent, codes, win, nrecv, census, causes, last_ts


rows = []
for d in sorted(glob.glob(os.path.join(RUNS, '*_r*'))):
    run_id = os.path.basename(d)
    if not INCLUDE_SMOKE and ('smoke' in run_id or 'incomplete' in run_id):
        continue
    run_case, run = run_id.split('_r', 1)
    cid, is_cost = case_of(run_case)
    if cid not in INDEX:
        continue                                  # not a held-out run (groups runs are handled by make_table.py)
    fam = INDEX[cid]['family']
    nets = glob.glob(os.path.join(d, 'Fuzz/RestlerResults/experiment*/logs/network.testing*.txt'))
    s, e = read(d + '/start_utc.txt'), read(d + '/end_utc.txt')
    row = dict(run_id=run_id, run_case=run_case, case=cid, family=fam, kind='cost' if is_cost else 'effectiveness',
               run=run, role=INDEX[cid]['role'], outcome=read(d + '/outcome.txt', 'MISSING'),
               exit_status=read(d + '/exit_status.txt'), start_utc=s, end_utc=e,
               wall_s=int((U(e) - U(s)).total_seconds()) if s and e else '',
               stopped_on_trigger=os.path.exists(d + '/stopped_on_trigger_utc.txt'), netlog_count=len(nets),
               expected=INDEX[cid]['expected'])
    try:
        row['preprocessing_s'] = json.load(open(d + '/inject_report.json')).get('preprocessing_seconds', '')
    except Exception:
        row['preprocessing_s'] = ''
    if len(nets) != 1:
        row['note'] = 'expected exactly 1 network log'; rows.append(row); continue
    first, trig, to_trig, sent, codes, win, nrecv, census, causes, last_ts = analyse(nets[0], fam)
    tot, wt = sum(codes.values()), sum(win.values())
    span = (T(last_ts) - T(first)).total_seconds() if first and last_ts else 0
    row.update(triggered=bool(trig), requests_sent=sent, requests_to_trigger=to_trig or '',
               time_to_trigger_s=round((T(trig) - T(first)).total_seconds(), 3) if trig and first else '',
               req_per_min=round(60 * sent / span, 2) if span else '',
               resp_2xx=codes['2xx'], resp_4xx=codes['4xx'], resp_5xx=codes['5xx'],
               share_4xx_pct=round(100 * codes['4xx'] / tot, 2) if tot else '',
               pass_rate_pct=round(100 * (codes['2xx'] + codes['5xx']) / tot, 2) if tot else '',
               pass_rate_window_pct=round(100 * (win['2xx'] + win['5xx']) / wt, 2) if wt >= WINDOW else '',
               causes_500=json.dumps(causes, sort_keys=True),
               values_sent=json.dumps({k: census[k] for k in sorted(census) if k in ('per_page', 'page', 'min_access_level')},
                                      sort_keys=True),
               raw_path=os.path.relpath(nets[0], ROOT))
    rows.append(row)

cols = ['run_id', 'case', 'family', 'kind', 'run', 'outcome', 'exit_status', 'triggered', 'requests_to_trigger',
        'time_to_trigger_s', 'requests_sent', 'req_per_min', 'resp_2xx', 'resp_4xx', 'resp_5xx', 'share_4xx_pct',
        'pass_rate_pct', 'pass_rate_window_pct', 'preprocessing_s', 'causes_500', 'values_sent', 'start_utc',
        'end_utc', 'wall_s', 'stopped_on_trigger', 'netlog_count', 'role', 'expected', 'raw_path', 'note']
with open(os.path.join(OUT, 'heldout_results.csv'), 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
    for r in rows:
        w.writerow({c: r.get(c, '') for c in cols})

num = lambda rs, k: [r[k] for r in rs if r.get(k) not in ('', None)]
med = lambda xs: statistics.median(xs) if xs else '-'
mean = lambda xs: round(statistics.mean(xs), 1) if xs else '-'
fmt = lambda xs: ', '.join(map(str, xs)) or '-'


def causes_union(rs):
    u = {}
    for r in rs:
        for k, v in json.loads(r.get('causes_500') or '{}').items():
            u[k] = u.get(k, 0) + v
    return ', '.join('%s (x%d)' % kv for kv in sorted(u.items())) or '-'


def zero_sent(rs, p):
    """Did any run in this group ever send <param>=0 / -1?  (proves reachability, or its absence)"""
    seen = {}
    for r in rs:
        for v, n in json.loads(r.get('values_sent') or '{}').get(p, {}).items():
            seen[v] = seen.get(v, 0) + n
    return seen


L = ['# Held-out results (generated by scripts/analyze_heldout.py; raw logs are the source of truth)', '',
     'Runs counted: %d effectiveness/cost runs (smoke/incomplete excluded). Independent families are listed once; '
     'repetitions measure run-to-run variation, not coverage.' % len(rows), '',
     '## Table H1. Effectiveness per configuration (kind = effectiveness)', '',
     '| case | role | runs | triggered | requests to trigger (each) | median req | time to trigger s (each) | median s | distinct 500 causes (unvalidated) |',
     '|---|---|---|---|---|---|---|---|---|']
eff = [r for r in rows if r['kind'] == 'effectiveness']
for case in [c for c in INDEX if any(r['case'] == c for r in eff)]:
    rs = [r for r in eff if r['case'] == case]
    rq, ts = num(rs, 'requests_to_trigger'), num(rs, 'time_to_trigger_s')
    L.append('| %s | %s | %d | %d/%d | %s | %s | %s | %s | %s |' % (case, INDEX[case]['role'], len(rs), len(rq), len(rs),
             fmt(rq), med(rq), fmt(ts), med(ts), causes_union(rs)))

L += ['', '## Table H2. Which boundary values each configuration actually sent (summed over its runs)', '',
      '| case | per_page values sent | page values sent |', '|---|---|---|']
for case in [c for c in INDEX if any(r['case'] == c for r in eff)]:
    rs = [r for r in eff if r['case'] == case]
    f = lambda p: ', '.join('%s:%d' % kv for kv in sorted(zero_sent(rs, p).items(), key=lambda kv: -kv[1])[:6]) or '-'
    L.append('| %s | %s | %s |' % (case, f('per_page'), f('page')))

L += ['', '## Table H3. Cost (kind = cost; non-stopping runs only; req/min is meaningless for runs stopped on trigger)', '',
      '| run case | grammar of | runs | requests/min (mean) | 4xx share %% (mean) | pass rate %% first %d resp (mean) | 5xx responses (sum) | preproc s |' % WINDOW,
      '|---|---|---|---|---|---|---|---|']
cost = [r for r in rows if r['kind'] == 'cost']
for rc in sorted({r['run_case'] for r in cost}):
    rs = [r for r in cost if r['run_case'] == rc]
    L.append('| %s | %s | %d | %s | %s | %s | %d | %s |' % (rc, rs[0]['case'], len(rs), mean(num(rs, 'req_per_min')),
             mean(num(rs, 'share_4xx_pct')), mean(num(rs, 'pass_rate_window_pct')), sum(num(rs, 'resp_5xx')),
             fmt(sorted(set(num(rs, 'preprocessing_s'))))))

L += ['', '## Table H4. Outcomes of every run (failures and timeouts are kept)', '',
      '| outcome | count |', '|---|---|']
for o in sorted({r['outcome'] for r in rows}):
    L.append('| %s | %d |' % (o, sum(1 for r in rows if r['outcome'] == o)))
L += ['', 'Notes: "distinct 500 causes" are request parameter pairs that received a 500 in the raw log. Each must be '
      'reproduced with curl (and the server-side exception compared) before being counted as a validated bug; '
      'endpoints that share one root cause count once.']
open(os.path.join(OUT, 'heldout_summary.md'), 'w').write('\n'.join(L) + '\n')
print('wrote derived/heldout_results.csv (%d rows) and derived/heldout_summary.md' % len(rows))
