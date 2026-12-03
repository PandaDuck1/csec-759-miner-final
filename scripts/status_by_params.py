#!/usr/bin/env python3
"""Cross-tabulate HTTP status by (per_page, min_access_level) for each run, from the raw network logs.
Purpose: explain pass-rate differences and attribute 500s (per_page=0 vs min_access_level=10 + statistics = Bug 3).
Run from the package root or the workdir/run folder:   python3 scripts/status_by_params.py [case ...]
Writes derived/status_by_params.txt"""
import glob, os, re, sys, collections
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
RUNS = os.path.join(ROOT, 'raw', 'runs') if os.path.isdir(os.path.join(ROOT, 'raw', 'runs')) else os.path.join(ROOT, 'runs')
LINE = re.compile(r"^\d{4}-\d\d-\d\d [\d:.]+: (Sending|Received): '(.*)")
ST = re.compile(r"HTTP/1\.1 (\d{3})"); PP = re.compile(r"per_page=([^&\s\\']*)"); MA = re.compile(r"min_access_level=([^&\s\\']*)")
want = set(sys.argv[1:])
out = []
for d in sorted(glob.glob(os.path.join(RUNS, '*_r*'))):
    case = os.path.basename(d).split('_r')[0]
    if want and case not in want: continue
    nets = glob.glob(os.path.join(d, 'Fuzz/RestlerResults/experiment*/logs/network.testing*.txt'))
    if len(nets) != 1: continue
    tab = collections.Counter(); last = None; n = 0
    for line in open(nets[0], errors='replace'):
        m = LINE.match(line)
        if not m: continue
        if m.group(1) == 'Sending': last = m.group(2)
        elif last is not None:
            s = ST.search(m.group(2))
            if not s: continue
            n += 1
            p = PP.search(last); a = MA.search(last)
            tab[(p.group(1) if p else '-', a.group(1) if a else '-', s.group(1))] += 1
            last = None
    out.append('== %s  (%d responses)  columns: per_page, min_access_level, status -> count' % (os.path.basename(d), n))
    bug3 = sum(c for (p, a, s), c in tab.items() if s == '500' and p != '0' and a == '10')
    out.append('   500s with per_page!=0 and min_access_level=10 (Bug 3 style): %d;  500s with per_page=0: %d' % (
        bug3, sum(c for (p, a, s), c in tab.items() if s == '500' and p == '0')))
    for k in sorted(tab): out.append('   %-6s %-6s %s  %d' % (k + (tab[k],)))
os.makedirs(os.path.join(ROOT, 'derived'), exist_ok=True)
open(os.path.join(ROOT, 'derived', 'status_by_params.txt'), 'w').write('\n'.join(out) + '\n')
print('\n'.join(out[:60])); print('... full table in derived/status_by_params.txt')