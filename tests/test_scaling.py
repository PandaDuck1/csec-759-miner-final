#!/usr/bin/env python3
"""Offline tests for the scaling kit: stub semantics, generated inputs, and the tool's decisions on them.
Run from the workdir:  python3 -m unittest discover -s tests -v   (needs stub/, scripts/gen_scaling.py, src/)"""
import json, os, subprocess, sys, tempfile, threading, unittest, urllib.request, urllib.error

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'src')); sys.path.insert(0, os.path.join(ROOT, 'stub'))
import boundary_inject as bi  # noqa: E402
import stub_server as stub  # noqa: E402

CFG = dict(names=['p1', 'p2', 'p3'], min=1, max=1000, target='p3', trigger_value=0)


class Stub(unittest.TestCase):
    def test_classify(self):
        q = lambda **kw: {k: [str(v)] for k, v in kw.items()}
        self.assertEqual(stub.classify(CFG, q(p1=1, p2=5, p3=7)), 200)
        self.assertEqual(stub.classify(CFG, q(p1=1, p2=5, p3=0)), 500)       # planted defect
        self.assertEqual(stub.classify(CFG, q(p1=0, p2=5, p3=0)), 400)       # masked by validation of p1
        self.assertEqual(stub.classify(CFG, q(p1=1, p2=5, p3=-1)), 400)
        self.assertEqual(stub.classify(CFG, q(p1=1, p2=1001, p3=3)), 400)
        self.assertEqual(stub.classify(CFG, q(p1=0, p2=5, p3=3)), 400)       # 0 on a non-target is just invalid
        self.assertEqual(stub.classify(CFG, q(p1=1, p2='x', p3=3)), 400)
        self.assertEqual(stub.classify(CFG, {'p3': ['0']}), 500)             # omitted others are optional

    def test_http_roundtrip(self):
        srv, stats = stub.serve(CFG, port=0)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            def get(path):
                try:
                    return urllib.request.urlopen('http://127.0.0.1:%d%s' % (port, path), timeout=5).status
                except urllib.error.HTTPError as e:
                    return e.code
            self.assertEqual(get('/api/v4/version'), 200)
            self.assertEqual(get('/api/v4/items?p1=1&p2=2&p3=3'), 200)
            self.assertEqual(get('/api/v4/items?p1=1&p2=2&p3=0'), 500)
            self.assertEqual(get('/api/v4/items?p1=-1&p2=2&p3=0'), 400)
            self.assertEqual(get('/api/v4/nope'), 404)
            self.assertEqual((stats['total'], stats['500'], stats['400'], stats['200']), (3, 1, 1, 1))
        finally:
            srv.shutdown()


class Generated(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        subprocess.check_call([sys.executable, '-I', os.path.join(ROOT, 'scripts/gen_scaling.py'), '--n', '3', '--k', '4'],
                              env=dict(os.environ))

    def idx(self, layout):
        return bi.index_integer_params(bi.load_spec(os.path.join(ROOT, 'cases/scaling/specs/%s_n3.yaml' % layout)))

    def test_layout_S_has_one_bounded_target_and_plain_others(self):
        idx = self.idx('S')
        self.assertEqual(sorted(k[2] for k in idx), ['p1', 'q1', 'q2'])
        self.assertEqual((idx[('/items', 'get', 'p1')]['minimum'], idx[('/items', 'get', 'p1')]['maximum']), (1, 1000))
        self.assertIsNone(idx[('/items', 'get', 'q1')]['minimum'])

    def test_layout_A_has_all_bounded(self):
        idx = self.idx('A')
        self.assertEqual(sorted(k[2] for k in idx), ['p1', 'p2', 'p3'])
        self.assertTrue(all(v['minimum'] == 1 and v['maximum'] == 1000 for v in idx.values()))

    def test_stub_configs_name_the_target(self):
        for layout, target in (('S', 'p1'), ('A', 'p3')):
            cfg = json.load(open(os.path.join(ROOT, 'cases/scaling/stub_%s_n3.json' % layout)))
            self.assertEqual(cfg['target'], target); self.assertEqual(len(cfg['names']), 3)

    def test_dictionaries(self):
        nz = json.load(open(os.path.join(ROOT, 'cases/scaling/dict_k4_nozero.json')))['restler_fuzzable_int']
        z = json.load(open(os.path.join(ROOT, 'cases/scaling/dict_k4_zero.json')))['restler_fuzzable_int']
        self.assertEqual(nz, ['1', '2', '3', '4']); self.assertEqual(z, ['0', '1', '2', '3', '4'])

    def run_tool(self, layout, names):
        L = ['# Endpoint: /items, method: Get', 'request = requests.Request([', '    primitives.restler_static_string("GET "),']
        for i, nme in enumerate(names):
            if i:
                L.append('    primitives.restler_static_string("&"),')
            L += ['    primitives.restler_static_string("%s="),' % nme, '    primitives.restler_fuzzable_int("1"),']
        L.append('])')
        g = os.path.join(self.tmp, 'g_%s.py' % layout)
        with open(g, 'w') as f:
            f.write('\n'.join(L))

        class A: pass
        a = A(); a.swagger, a.grammar = os.path.join(ROOT, 'cases/scaling/specs/%s_n3.yaml' % layout), g
        a.dict = os.path.join(ROOT, 'cases/scaling/dict_k4_nozero.json'); a.out_dir = os.path.join(self.tmp, 'o_' + layout)
        a.mode, a.settings, a.boundaries, a.extremes = 'scoped', None, None, None
        return bi.run(a)

    def test_scoped_selects_only_the_bounded_target_in_layout_S(self):
        rep = self.run_tool('S', ['p1', 'q1', 'q2'])
        self.assertEqual([d['param'] for d in rep['decisions'] if d['selected']], ['p1'])
        sel = [d for d in rep['decisions'] if d['selected']][0]
        self.assertEqual(sel['reason'], 'spec declares minimum/maximum')
        self.assertEqual(sel['candidates'], ['1', '2', '3', '4', '0', '-1', '1000', '1001'])
        self.assertEqual(rep['combination_space_after']['GET /items'], 8 * 4 * 4)

    def test_scoped_selects_all_n_in_layout_A(self):
        rep = self.run_tool('A', ['p1', 'p2', 'p3'])
        self.assertEqual(rep['selected'], 3)
        self.assertEqual(rep['combination_space_after']['GET /items'], 8 ** 3)


if __name__ == '__main__':
    unittest.main()
