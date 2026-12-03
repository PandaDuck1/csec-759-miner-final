#!/usr/bin/env python3
"""Build derived/results.csv and derived/summary.md from raw/runs/*/ (raw network logs are the source of truth).
Extends the A2 script: adds prototype/ablation IDs, cost measures, comparison and regression tables.
Run from anywhere:  python3 scripts/make_table.py [--window K]"""
import csv, glob, json, os, re, statistics, sys
from datetime import datetime

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
RUNS = os.path.join(ROOT, 'raw', 'runs') if os.path.isdir(os.path.join(ROOT, 'raw', 'runs')) else os.path.join(ROOT, 'runs')
OUT = os.path.join(ROOT, 'derived'); os.makedirs(OUT, exist_ok=True)
WINDOW = int(sys.argv[sys.argv.index('--window') + 1]) if '--window' in sys.argv else 100   # first K requests for pass rate

LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+): (Sending|Received): '(.*)")
STATUS = re.compile(r"HTTP/1\.1 (\d{3})")
BUG4 = re.compile(r"per_page=0(?![0-9])")
PP = re.compile(r"per_page=([^&\s\\']*)")
MAL = re.compile(r"min_access_level=([^&\s\\']*)")
T = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M:%S.%f")
U = lambda s: datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")

def read(p, default=''):
    try: return open(p).read().strip()
    except OSError: return default

def load_expected():
    exp = {}
    p = os.path.join(ROOT, 'cases', 'case_index.csv')
    if os.path.exists(p):
        for r in csv.DictReader(open(p)):
            exp[r['ID']] = (r['expected'], 'cases/case_index.csv; oracle raw/oracle/')
    exp['Pw'] = ('Same grammar as Pp, early stop disabled: pass-rate window run', 'cases/Pp')
    return exp
EXPECTED = load_expected()

def analyse(net):
    first = trig = None; sent = 0; to_trig = None; last_send = ''; last_ts = None
    codes = {'2xx': 0, '4xx': 0, '5xx': 0, 'other': 0}; win = {'2xx': 0, '4xx': 0, '5xx': 0, 'other': 0}
    ppv, mav, nrecv = {}, {}, 0
    with open(net, errors='replace') as f:
        for line in f:
            m = LINE.match(line)
            if not m: continue
            ts, kind, rest = m.groups(); last_ts = ts
            if kind == 'Sending':
                sent += 1; last_send = rest
                first = first or ts
                v = PP.search(rest); k = v.group(1) if v else '(omitted)'; ppv[k] = ppv.get(k, 0) + 1
                a = MAL.search(rest); k = a.group(1) if a else '(omitted)'; mav[k] = mav.get(k, 0) + 1
            else:
                s = STATUS.search(rest)
                if not s: continue
                nrecv += 1
                c = s.group(1)[0] + 'xx'; c = c if c in codes else 'other'
                codes[c] += 1
                if nrecv <= WINDOW: win[c] += 1
                if trig is None and s.group(1) == '500' and BUG4.search(last_send): trig, to_trig = ts, sent
    return first, trig, to_trig, sent, codes, win, nrecv, ppv, mav, last_ts

rows = []
for d in sorted(glob.glob(os.path.join(RUNS, '*_r*'))):
    run_id = os.path.basename(d); case, run = run_id.split('_r')
    nets = glob.glob(os.path.join(d, 'Fuzz/RestlerResults/experiment*/logs/network.testing*.txt'))
    s, e = read(d + '/start_utc.txt'), read(d + '/end_utc.txt')
    row = dict(case=case, run=run, run_id=run_id, outcome=read(d + '/outcome.txt', 'MISSING'), exit_status=read(d + '/exit_status.txt'),
               budget_h=(re.search(r'budget_h=([0-9.]+)', read(d + '/meta.txt')) or [None, ''])[1],
               start_utc=s, end_utc=e, wall_s=int((U(e) - U(s)).total_seconds()) if s and e else '',
               stopped_on_trigger=os.path.exists(d + '/stopped_on_trigger_utc.txt'), netlog_count=len(nets))
    try: row['preprocessing_s'] = json.load(open(d + '/inject_report.json')).get('preprocessing_seconds', 0)
    except Exception: row['preprocessing_s'] = ''
    if len(nets) != 1:
        row['note'] = 'expected exactly 1 network log'; rows.append(row); continue
    first, trig, to_trig, sent, codes, win, nrecv, ppv, mav, last_ts = analyse(nets[0])
    tot = sum(codes.values()); wt = sum(win.values())
    span = (T(last_ts) - T(first)).total_seconds() if first and last_ts else 0
    row.update(first_request_ts=first or '', trigger_ts=trig or '',
               time_to_trigger_s=round((T(trig) - T(first)).total_seconds(), 3) if trig and first else '',
               requests_sent=sent, requests_to_trigger=to_trig or '', req_per_min=round(60 * sent / span, 2) if span else '',
               resp_2xx=codes['2xx'], resp_4xx=codes['4xx'], resp_5xx=codes['5xx'],
               share_4xx_pct=round(100 * codes['4xx'] / tot, 2) if tot else '',
               pass_rate_pct=round(100 * (codes['2xx'] + codes['5xx']) / tot, 2) if tot else '',
               pass_rate_window_pct=round(100 * (win['2xx'] + win['5xx']) / wt, 2) if wt >= WINDOW else '',
               per_page_sent=json.dumps(ppv, sort_keys=True), min_access_level_sent=json.dumps(mav, sort_keys=True))
    exp = EXPECTED.get(case, ('', ''))
    row.update(expected=exp[0], basis=exp[1], raw_path=os.path.relpath(nets[0], ROOT),
               interpretation=('per_page=0 -> 500 at request #%s' % to_trig) if trig else
               'no per_page=0 request got a 500 (not found in this budget; not proof of absence)')
    rows.append(row)

cols = ['case','run','run_id','outcome','exit_status','budget_h','start_utc','end_utc','wall_s','stopped_on_trigger',
        'first_request_ts','trigger_ts','time_to_trigger_s','requests_sent','requests_to_trigger','req_per_min',
        'resp_2xx','resp_4xx','resp_5xx','share_4xx_pct','pass_rate_pct','pass_rate_window_pct','preprocessing_s',
        'per_page_sent','min_access_level_sent','netlog_count','expected','basis','interpretation','raw_path','note']
with open(os.path.join(OUT, 'results.csv'), 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
    for r in rows: w.writerow({c: r.get(c, '') for c in cols})

num = lambda rs, k: [r[k] for r in rs if r.get(k) not in ('', None)]
med = lambda xs: statistics.median(xs) if xs else '-'
mean = lambda xs: round(statistics.mean(xs), 1) if xs else '-'
fmt = lambda xs: ', '.join(map(str, xs)) or '-'

L = ['## Table 1. Per configuration (each row = runs of that case ID)', '',
     '| case | runs | triggered | requests to trigger (each) | median req | time to trigger s (each) | median s | requests/min (mean) | 4xx share %% (mean) | pass rate %% first %d resp (mean) | preproc s |' % WINDOW,
     '|---|---|---|---|---|---|---|---|---|---|---|']
for case in sorted({r['case'] for r in rows}):
    rs = [r for r in rows if r['case'] == case]
    ts, rq = num(rs, 'time_to_trigger_s'), num(rs, 'requests_to_trigger')
    L.append('| %s | %d | %d/%d | %s | %s | %s | %s | %s | %s | %s | %s |' % (case, len(rs), len(rq), len(rs), fmt(rq), med(rq), fmt(ts), med(ts),
             mean(num(rs, 'req_per_min')), mean(num(rs, 'share_4xx_pct')), mean(num(rs, 'pass_rate_window_pct')), fmt(sorted(set(num(rs, 'preprocessing_s'))))))

L += ['', '## Table 2. Baseline vs prototype (primary, control, variant)', '',
      '| family | baseline | prototype | trigger b -> p | median requests to trigger b -> p | median time s b -> p | verdict vs expectation |', '|---|---|---|---|---|---|---|']
for fam, (b, p) in {'P primary': ('Pb', 'Pp'), 'C control': ('Cb', 'Cp'), 'V variant': ('Vb', 'Vp')}.items():
    rb, rp = [r for r in rows if r['case'] == b], [r for r in rows if r['case'] == p]
    if not rb or not rp: continue
    L.append('| %s | %s | %s | %d/%d -> %d/%d | %s -> %s | %s -> %s | see notes/prediction.md |' % (fam, b, p,
             len(num(rb, 'requests_to_trigger')), len(rb), len(num(rp, 'requests_to_trigger')), len(rp),
             med(num(rb, 'requests_to_trigger')), med(num(rp, 'requests_to_trigger')), med(num(rb, 'time_to_trigger_s')), med(num(rp, 'time_to_trigger_s'))))

L += ['', '## Table 3. Regression: pass rate over the first %d responses (tolerance = max(5 pp, baseline run-to-run range), A2 plan)' % WINDOW, '',
      '| comparison | baseline values | prototype values | delta of means (pp) | tolerance (pp) | within tolerance |', '|---|---|---|---|---|---|']
for b, p in [('Pb', 'Pw'), ('Cb', 'Cp'), ('Vb', 'Vp'), ('Pw', 'Pa')]:
    xb = num([r for r in rows if r['case'] == b], 'pass_rate_window_pct'); xp = num([r for r in rows if r['case'] == p], 'pass_rate_window_pct')
    if not xb or not xp: continue
    tol = max(5.0, (max(xb) - min(xb)))
    dlt = statistics.mean(xp) - statistics.mean(xb)
    L.append('| %s -> %s | %s | %s | %+.1f | %.1f | %s |' % (b, p, fmt(xb), fmt(xp), dlt, tol, 'yes' if abs(dlt) <= tol else 'NO'))

L += ['', 'Definitions: trigger = a request containing per_page=0 that receives a 500 (network.testing*.txt); requests to trigger = Sending lines up to and including that request;',
      'time to trigger = trigger response timestamp - first request timestamp; pass rate = (2xx+5xx)/all responses (paper definition) over the first %d responses (runs with fewer responses are blank);' % WINDOW,
      'requests/min = Sending lines / (last timestamp - first timestamp); preproc s = boundary_inject.py wall time recorded in inject_report.json (baseline: none).',
      'Runs that stop at the first trigger have truncated counts; windowed pass rate needs runs that reach %d responses (use case Pw for Pp).' % WINDOW,
      'Source: derived/results.csv (computed by scripts/make_table.py from raw network logs).']
open(os.path.join(OUT, 'summary.md'), 'w').write('\n'.join(L) + '\n')
print('\n'.join(L))
