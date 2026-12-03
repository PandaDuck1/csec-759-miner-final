#!/usr/bin/env python3
"""Unit tests for src/boundary_inject.py.  Run:  python3 -m unittest discover -s tests -v
These tests need no Docker, no GitLab, no network."""
import json, os, shutil, sys, tempfile, unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'src'))
import boundary_inject as bi  # noqa: E402

SPEC = os.path.join(ROOT, 'cases/common/gitlab-groups-bugs.yaml')
GRAMMAR = os.path.join(ROOT, 'cases/common/grammar.py')
DICT_P = os.path.join(ROOT, 'cases/dictP.json')


def rd(p):
    with open(p) as f:
        return f.read()


def wr(p, t):
    with open(p, 'w') as f:
        f.write(t)


class Args:
    def __init__(self, out, mode='scoped', spec=SPEC, grammar=GRAMMAR, dic=DICT_P, boundaries=None):
        self.swagger, self.grammar, self.dict = spec, grammar, dic
        self.out_dir, self.mode, self.settings, self.boundaries = out, mode, None, boundaries


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # --- T1 schema index and decision rule --------------------------------------------
    def test_index_finds_three_integer_params(self):
        idx = bi.index_integer_params(bi.load_spec(SPEC))
        self.assertEqual({k[2] for k in idx}, {'min_access_level', 'per_page', 'page'})

    def test_scoped_selects_pagination_only(self):
        rep = bi.run(Args(self.tmp, 'scoped'))
        sel = {d['param']: d['selected'] for d in rep['decisions']}
        self.assertEqual(sel, {'min_access_level': False, 'per_page': True, 'page': True})

    def test_all_mode_selects_every_integer(self):
        rep = bi.run(Args(self.tmp, 'all'))
        self.assertTrue(all(d['selected'] for d in rep['decisions']))

    # --- T2 candidate derivation ------------------------------------------------------
    def test_candidates_P(self):
        rep = bi.run(Args(self.tmp, 'scoped'))
        c = {d['param']: d['candidates'] for d in rep['decisions'] if d['selected']}
        self.assertEqual(c['per_page'], ['1', '10', '0', '-1'])      # shared ints first, then boundaries

    def test_candidates_dedupe_when_zero_already_present(self):
        info = dict(minimum=None, maximum=None)
        self.assertEqual(bi.derive_candidates(info, ['0', '1', '-1']), ['0', '1', '-1'])

    def test_declared_bounds_add_min_minus_one_and_max_plus_one(self):
        info = dict(minimum=1, maximum=100)
        self.assertEqual(bi.derive_candidates(info, ['5']), ['5', '0', '-1', '1', '100', '101'])

    def test_no_zero_ablation_never_offers_zero(self):
        rep = bi.run(Args(self.tmp, 'scoped', boundaries='-1'))
        for d in rep['decisions']:
            if d['selected']:
                self.assertEqual(d['candidates'], ['1', '10', '-1'])
                self.assertNotIn('0', d['candidates'])

    # --- T3 grammar rewrite -----------------------------------------------------------
    def test_rewrite_touches_only_selected_lines_and_compiles(self):
        rep = bi.run(Args(self.tmp, 'scoped'))
        old = rd(GRAMMAR).split('\n')
        new = rd(os.path.join(self.tmp, 'grammar.py')).split('\n')
        self.assertEqual(len(old), len(new))
        changed = [i for i, (a, b) in enumerate(zip(old, new)) if a != b]
        self.assertEqual(len(changed), 2)                              # per_page and page
        for i in changed:
            self.assertIn('restler_fuzzable_int', old[i])
            self.assertIn('restler_custom_payload', new[i])
        self.assertIn('restler_fuzzable_int("1")', '\n'.join(new))   # min_access_level untouched
        compile(rd(os.path.join(self.tmp, 'grammar.py')), 'grammar.py', 'exec')

    def test_every_tag_in_grammar_exists_in_dictionary(self):
        bi.run(Args(self.tmp, 'scoped'))
        text = rd(os.path.join(self.tmp, 'grammar.py'))
        d = json.loads(rd(os.path.join(self.tmp, 'dict.json')))
        import re
        for tag in re.findall(r'restler_custom_payload\("([^"]+)"', text):
            self.assertIn(tag, d['restler_custom_payload'])
            self.assertGreater(len(d['restler_custom_payload'][tag]), 0)
        self.assertEqual(d['restler_fuzzable_int'], ['1', '10'])       # shared list unchanged

    def test_off_mode_is_identity(self):
        bi.run(Args(self.tmp, 'off'))
        self.assertEqual(rd(GRAMMAR), rd(os.path.join(self.tmp, 'grammar.py')))
        self.assertEqual(json.loads(rd(DICT_P)), json.loads(rd(os.path.join(self.tmp, 'dict.json'))))

    def test_idempotent(self):
        bi.run(Args(self.tmp, 'scoped'))
        tmp2 = tempfile.mkdtemp()
        try:
            bi.run(Args(tmp2, 'scoped', grammar=os.path.join(self.tmp, 'grammar.py'),
                        dic=os.path.join(self.tmp, 'dict.json')))
            self.assertEqual(rd(os.path.join(self.tmp, 'grammar.py')),
                             rd(os.path.join(tmp2, 'grammar.py')))
        finally:
            shutil.rmtree(tmp2, ignore_errors=True)

    # --- T4 not hard-coded: a different spec/grammar gives the decisions its schema implies
    def test_generalises_to_other_param_names_and_declared_bounds(self):
        spec = {'swagger': '2.0', 'paths': {'/items': {'get': {'parameters': [
            {'name': 'limit', 'in': 'query', 'type': 'integer'},
            {'name': 'level', 'in': 'query', 'type': 'integer', 'enum': [1, 2, 3]},
            {'name': 'depth', 'in': 'query', 'type': 'integer', 'minimum': 1, 'maximum': 5},
            {'name': 'owner_id', 'in': 'query', 'type': 'integer'}]}}}}
        sp = os.path.join(self.tmp, 's.json'); wr(sp, json.dumps(spec))
        gram = '\n'.join(['# Endpoint: /items, method: Get', 'request = requests.Request(['] + sum(
            [['    primitives.restler_static_string("%s=")' % n + ',', '    primitives.restler_fuzzable_int("1"),']
             for n in ('limit', 'level', 'depth', 'owner_id')], []) + ['])'])
        gp = os.path.join(self.tmp, 'g.py'); wr(gp, gram)
        dp = os.path.join(self.tmp, 'd.json'); wr(dp, json.dumps({'restler_fuzzable_int': ['7']}))
        out = os.path.join(self.tmp, 'out')
        rep = bi.run(Args(out, 'scoped', spec=sp, grammar=gp, dic=dp))
        sel = {d['param']: d['selected'] for d in rep['decisions']}
        self.assertEqual(sel, {'limit': True, 'level': False, 'depth': True, 'owner_id': False})
        cand = {d['param']: d['candidates'] for d in rep['decisions'] if d['selected']}
        self.assertEqual(cand['depth'], ['7', '0', '-1', '1', '5', '6'])

    # --- T5 report content used for the cost table ------------------------------------
    def test_report_has_cost_fields(self):
        rep = bi.run(Args(self.tmp, 'scoped'))
        self.assertGreaterEqual(rep['preprocessing_seconds'], 0)
        self.assertGreater(rep['combination_space_after']['GET /groups'],
                           rep['combination_space_before']['GET /groups'])


if __name__ == '__main__':
    unittest.main()
