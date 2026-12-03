#!/usr/bin/env python3
"""Scaling analysis from raw logs.   python3 scripts/analyze_scaling.py
Reads raw/runs/<L>n<N>k<K><cfg>_r<rep>   (L = S mixed layout or A all-bounded layout) (or runs/...), writes derived/scaling_results.csv and derived/scaling_summary.md.
Per cell (n, k, cfg): reps, triggered x/y (success rate), requests to trigger (each), median time to trigger, mean requests
sent, combination space (from inject_report.json for cfg p; computed for z), tool preprocessing time, and the analytic
probability that ONE rendered combination hits the defect:  P = (1/c) * (v/c)^(n-1),  c = candidates for the target
parameter, v = those inside the valid range [1,1000]  (explanatory only: measured values are the results).
A run is a trigger iff a request with <target>=0 got HTTP 500 (target = p1 in layout S, p<n> in layout A).
Smoke and incomplete runs are ignored."""
import csv, glob, json, os, re, statistics, sys
from datetime import datetime
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
RUNS = os.path.join(ROOT, 'raw', 'runs') if os.path.isdir(os.path.join(ROOT, 'raw', 'runs')) else os.path.join(ROOT, 'runs')
OUT = os.path.join(ROOT, 'derived'); os.makedirs(OUT, exist_ok=True)
LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+): (Sending|Received): '(.*)")
STATUS = re.compile(r"HTTP/1\.1 (\d{3})")
T = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M:%S.%f")
NAME = re.compile(r'^([SA])n(\d+)k(\d+)([zpb])_r(\w+)$')
LO, HI = 1, 1000


def read(p, d=''):
    try:
        return open(p).read().strip()
    except OSError:
        return d


def target_of(layout, n):
    return 'p1' if layout == 'S' else 'p%d' % n


def analyse(net, target):
    trig_re = re.compile(r'[?&]%s=0(?![0-9])' % target)
    first = trig = last_send = None; sent = to_trig = 0; codes = {}
    with open(net, errors='replace') as f:
        for line in f:
            m = LINE.match(line)
            if not m:
                continue
            ts, kind, rest = m.groups()
            if kind == 'Sending':
                sent += 1; last_send = rest; first = first or ts
            else:
                s = STATUS.search(rest)
                if s:
                    codes[s.group(1)[0] + 'xx'] = codes.get(s.group(1)[0] + 'xx', 0) + 1
                    if trig is None and s.group(1) == '500' and last_send and trig_re.search(last_send.split(' HTTP/')[0]):
                        trig, to_trig = ts, sent
    return first, trig, to_trig, sent, codes


def analytic(layout, cfg, n, k, cands):
    """P(one rendered combination hits the defect): target must be 0, every other parameter must be valid.
    Other parameters draw from: the target's candidate list (layout A, cfg p: all are selected), or the shared
    dictionary (layout S cfg p: the plain params are not selected -> 1..k, all valid; cfg z: 0..k)."""
    c = len(cands)
    if not c or '0' not in cands:
        return 0.0
    if layout == 'A' and cfg == 'p':
        other = sum(1 for x in cands if LO <= int(x) <= HI) / c
    elif cfg == 'z':
        other = k / (k + 1.0)
    else:
        other = 1.0
    return (1.0 / c) * other ** (n - 1)


rows = []
for d in sorted(glob.glob(os.path.join(RUNS, '[SA]n*_r*'))):
    m = NAME.match(os.path.basename(d))
    if not m or 'smoke' in d or 'incomplete' in d:
        continue
    layout, n, k, cfg, rep = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4), m.group(5)
    target = target_of(layout, n)
    nets = glob.glob(os.path.join(d, 'Fuzz/RestlerResults/experiment*/logs/network.testing*.txt'))
    row = dict(run_id=os.path.basename(d), layout=layout, n=n, k=k, cfg=cfg, rep=rep, outcome=read(d + '/outcome.txt', 'MISSING'),
               exit_status=read(d + '/exit_status.txt'), netlog_count=len(nets))
    try:
        rpt = json.load(open(d + '/inject_report.json'))
    except Exception:
        rpt = {}
    row['preprocessing_s'] = rpt.get('preprocessing_seconds', '')
    comb = (rpt.get('combination_space_after') or {}).get('GET /items')
    cands = None
    for dec in rpt.get('decisions', []):
        if dec.get('selected') and dec['param'] == target:
            cands = dec['candidates']
    if cfg == 'p' and cands is None and rpt.get('mode', '').startswith('baseline') is False:
        row['note'] = 'prototype run without a selected target parameter'
    if cands is None:
        cands = [str(i) for i in range(0 if cfg == 'z' else 1, k + 1)]
    row['candidates_per_param'] = len(cands)
    row['combination_space'] = comb if comb else (len(cands) ** n if cfg != 'p' else '')
    row['analytic_p_per_combination'] = round(analytic(layout, cfg, n, k, cands), 6)
    if len(nets) == 1:
        first, trig, to_trig, sent, codes = analyse(nets[0], target)
        row.update(triggered=bool(trig), requests_to_trigger=to_trig or '', requests_sent=sent,
                   time_to_trigger_s=round((T(trig) - T(first)).total_seconds(), 3) if trig and first else '',
                   resp_4xx=codes.get('4xx', 0), resp_5xx=codes.get('5xx', 0), raw_path=os.path.relpath(nets[0], ROOT))
    else:
        row['note'] = 'expected exactly 1 network log'
    rows.append(row)

cols = ['run_id', 'layout', 'n', 'k', 'cfg', 'rep', 'outcome', 'exit_status', 'triggered', 'requests_to_trigger', 'time_to_trigger_s',
        'requests_sent', 'resp_4xx', 'resp_5xx', 'candidates_per_param', 'combination_space', 'analytic_p_per_combination',
        'preprocessing_s', 'netlog_count', 'raw_path', 'note']
with open(os.path.join(OUT, 'scaling_results.csv'), 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
    for r in rows:
        w.writerow({c: r.get(c, '') for c in cols})

num = lambda rs, k: [r[k] for r in rs if r.get(k) not in ('', None)]
med = lambda xs: statistics.median(xs) if xs else '-'
ks = sorted({r['k'] for r in rows})
L = ['# Scaling results (stub server; generated by scripts/analyze_scaling.py)', '',
     'Synthetic specs: n integer parameters, valid range [1,1000]; planted defect = target parameter 0 with every other parameter '
     'valid (an invalid value anywhere gives 400, masking it). Layout S: target p1 is the only bounded parameter, the rule selects only it '
     '(this encodes the assumption that selection picks the right parameter). Layout A: all n parameters bounded, the rule selects all. '
     'cfg z = baseline with 0 in the shared dictionary (0..k); cfg p = prototype on 1..k; cfg b = baseline without 0 (sanity). '
     'Runs: %d. Synthetic data: shows behaviour over the tested (n,k) range only, not real-world coverage.' % len(rows), '']


def matrix(layout, title, cfg, fn):
    rs_all = [r for r in rows if r['layout'] == layout and r['cfg'] == cfg]
    if not rs_all:
        return
    ns = sorted({r['n'] for r in rs_all}); kk = sorted({r['k'] for r in rs_all})
    L.extend(['### ' + title, '', '| n \\ k | ' + ' | '.join(map(str, kk)) + ' |', '|---|' + '---|' * len(kk)])
    for n in ns:
        cells = []
        for k in kk:
            rs = [r for r in rs_all if r['n'] == n and r['k'] == k]
            cells.append(fn(rs) if rs else '.')
        L.append('| %d | %s |' % (n, ' | '.join(cells)))
    L.append('')


NAMES = {'z': 'baseline with 0 in the shared dictionary', 'p': 'prototype', 'b': 'baseline without 0 (sanity)'}
for layout in ('S', 'A'):
    if not any(r['layout'] == layout for r in rows):
        continue
    L.append('## Layout %s' % layout)
    for cfg in ('z', 'p', 'b'):
        matrix(layout, 'Success (runs that hit the defect / runs), %s' % NAMES[cfg], cfg, lambda rs: '%d/%d' % (len(num(rs, 'requests_to_trigger')), len(rs)))
        matrix(layout, 'Median requests to trigger, %s' % NAMES[cfg], cfg, lambda rs: str(med(num(rs, 'requests_to_trigger'))))
        matrix(layout, 'Median time to trigger (s), %s' % NAMES[cfg], cfg, lambda rs: str(med(num(rs, 'time_to_trigger_s'))))
    matrix(layout, 'Combination space per request (candidate product), prototype', 'p', lambda rs: str(med(num(rs, 'combination_space'))))
    for cfg in ('p', 'z'):
        matrix(layout, 'Analytic P(one rendered combination triggers), %s' % NAMES[cfg], cfg, lambda rs: '%.2e' % med(num(rs, 'analytic_p_per_combination')))
    matrix(layout, 'Tool preprocessing time (s), prototype', 'p', lambda rs: '%.3f' % med(num(rs, 'preprocessing_s')) if num(rs, 'preprocessing_s') else '-')
L += ['## Outcomes (failures and timeouts are kept)', '', '| outcome | count |', '|---|---|']
for o in sorted({r['outcome'] for r in rows}):
    L.append('| %s | %d |' % (o, sum(1 for r in rows if r['outcome'] == o)))
open(os.path.join(OUT, 'scaling_summary.md'), 'w').write('\n'.join(L) + '\n')
print('wrote derived/scaling_results.csv (%d rows) and derived/scaling_summary.md' % len(rows))
