#!/usr/bin/env python3
"""Build cases/<ID>/{grammar.py,dict.json,inject_report.json,grammar.diff} for every row of
cases/heldout/case_index.csv, from the grammars compiled by scripts/compile_heldout.sh.
Runs on the host or in the container; needs python3 + PyYAML.   python3 scripts/make_heldout_cases.py"""
import csv, hashlib, os, shutil, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'src'))
import boundary_inject as bi  # noqa: E402


class A:
    pass


rows = list(csv.DictReader(open(os.path.join(ROOT, 'cases/heldout/case_index.csv'))))
md5 = []
for r in rows:
    fam, cid = r['family'], r['ID']
    comp = os.path.join(ROOT, 'cases/heldout/compiled', fam)
    spec = os.path.join(ROOT, 'cases/heldout/specs', fam + '.yaml')
    gram = os.path.join(comp, 'grammar.py')
    if not os.path.exists(gram):
        sys.exit('missing %s: run scripts/compile_heldout.sh first' % gram)
    out = os.path.join(ROOT, 'cases', cid)
    shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
    dic = os.path.join(ROOT, 'cases', r['dict'])
    if r['mode'] == 'baseline':
        shutil.copy(gram, os.path.join(out, 'grammar.py')); shutil.copy(dic, os.path.join(out, 'dict.json'))
        open(os.path.join(out, 'inject_report.json'), 'w').write('{"mode":"baseline (no tool)"}')
    else:
        a = A(); a.swagger, a.grammar, a.dict, a.out_dir = spec, gram, dic, out
        a.mode, a.settings = r['mode'], os.path.join(ROOT, 'cases/common/engine_settings.json')
        a.boundaries = r['boundaries'] or None
        a.extremes = r['extremes'] or None
        rep = bi.run(a)
        print('[%s] %s selected %d/%d' % (cid, r['mode'], rep['selected'], rep['integer_params_in_grammar']),
              [(d['param'], d.get('candidates')) for d in rep['decisions'] if d.get('selected')])
        if r['mode'] == 'scoped' and rep['selected'] == 0 and r['boundaries'] == '':
            print('   note: nothing selected for %s (prototype grammar == baseline grammar)' % cid)
    for f in ('grammar.py', 'dict.json'):
        md5.append('%s  %s/%s' % (hashlib.md5(open(os.path.join(out, f), 'rb').read()).hexdigest(), cid, f))
open(os.path.join(ROOT, 'cases/heldout/case_md5sums.txt'), 'w').write('\n'.join(md5) + '\n')
print('wrote %d cases; md5 list in cases/heldout/case_md5sums.txt' % len(rows))
