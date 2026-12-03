#!/usr/bin/env python3
"""Build cases/<L>n<N>k<K><cfg>/ (L = S mixed layout or A all-bounded layout) for every compiled scaling spec.
  cfg z : BASELINE with 0 already in the shared dictionary (0..K)  - the strong simple baseline ("just add 0")
  cfg p : PROTOTYPE (scoped) on the no-zero dictionary (1..K)
  cfg b : BASELINE no-zero dictionary (1..K) - sanity only, built for the cells in --sanity-b (default 3,4)
Usage: python3 scripts/make_scaling_cases.py [--sanity-b 3,4]"""
import argparse, glob, json, os, re, shutil, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'src'))
import boundary_inject as bi  # noqa: E402


class A:
    pass


ap = argparse.ArgumentParser(); ap.add_argument('--sanity-b', default='3,4'); a_ = ap.parse_args()
sn, sk = (int(x) for x in a_.sanity_b.split(','))
ks = sorted(int(re.search(r'dict_k(\d+)_nozero', p).group(1)) for p in glob.glob(os.path.join(ROOT, 'cases/scaling/dict_k*_nozero.json')))
built = 0
for gdir in sorted(glob.glob(os.path.join(ROOT, 'cases/scaling/compiled/*_n*'))):
    fam = os.path.basename(gdir); pfx, n = fam[0], int(fam.split('_n')[1])
    gram, spec = os.path.join(gdir, 'grammar.py'), os.path.join(ROOT, 'cases/scaling/specs/%s.yaml' % fam)
    for k in ks:
        dz, dn = (os.path.join(ROOT, 'cases/scaling/dict_k%d_%s.json' % (k, t)) for t in ('zero', 'nozero'))
        for cfg in ('z', 'p', 'b'):
            if cfg == 'b' and (pfx != 'S' or (n, k) != (sn, sk)):
                continue
            cid = '%sn%dk%d%s' % (pfx, n, k, cfg); out = os.path.join(ROOT, 'cases', cid)
            shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
            if cfg in ('z', 'b'):
                shutil.copy(gram, os.path.join(out, 'grammar.py')); shutil.copy(dz if cfg == 'z' else dn, os.path.join(out, 'dict.json'))
                open(os.path.join(out, 'inject_report.json'), 'w').write('{"mode":"baseline (no tool)"}')
            else:
                a = A(); a.swagger, a.grammar, a.dict, a.out_dir = spec, gram, dn, out
                a.mode, a.settings, a.boundaries, a.extremes = 'scoped', os.path.join(ROOT, 'cases/common/engine_settings.json'), None, None
                rep = bi.run(a)
                want = 1 if pfx == 'S' else n
                assert rep['selected'] == want, '%s: expected %d selected, got %d' % (cid, want, rep['selected'])
            built += 1
print('built %d scaling cases' % built)
