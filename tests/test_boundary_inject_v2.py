#!/usr/bin/env python3
"""Tests for the v2 additions of src/boundary_inject.py: rule variants, JSON-body and path
integers, int32 extremes, and the real compiled Commits grammar (cases/heldout/commits_full/).
Run:  python3 -m unittest discover -s tests -v      (no Docker, GitLab or network needed)"""
import json, os, re, shutil, sys, tempfile, unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'src'))
import boundary_inject as bi  # noqa: E402

FULL = os.path.join(ROOT, 'cases/heldout/commits_full')
FULL_SPEC, FULL_GRAMMAR, FULL_DICT = (os.path.join(FULL, n) for n in ('spec.yaml', 'grammar.py', 'dict.json'))


def rd(p):
    with open(p) as f:
        return f.read()


def wr(p, t):
    with open(p, 'w') as f:
        f.write(t)


class Args:
    def __init__(self, out, spec, grammar, dic, mode='scoped', boundaries=None, extremes=None):
        self.swagger, self.grammar, self.dict = spec, grammar, dic
        self.out_dir, self.mode, self.settings = out, mode, None
        self.boundaries, self.extremes = boundaries, extremes


# A synthetic POST whose grammar follows the exact text layout of the committed compiled grammars
# (multi-line static strings that end with  "<key>":""")  followed by the value primitive).
BODY_SPEC = {'swagger': '2.0', 'paths': {
    '/things/{tid}/items': {'post': {'parameters': [
        {'name': 'tid', 'in': 'path', 'type': 'integer', 'required': True},
        {'name': 'body', 'in': 'body', 'schema': {'type': 'object', 'properties': {
            'title': {'type': 'string'},
            'timeout': {'type': 'integer'},
            'depth': {'type': 'integer', 'minimum': 1, 'maximum': 9},
            'owner_ref': {'type': 'integer'},
            'kind': {'type': 'integer', 'enum': [1, 2]},
            'sub': {'type': 'object', 'properties': {'page_size': {'type': 'integer'}}}}}}]}}}}


def body_grammar():
    L = ['# Endpoint: /things/{tid}/items, method: Post', 'request = requests.Request([']
    for t in ['POST ', '/', 'api', '/', 'v4', '/', 'things', '/']:
        L.append('    primitives.restler_static_string("%s"),' % t)
    L.append('    primitives.restler_fuzzable_int("1"),')
    for t in ['/', 'items']:
        L.append('    primitives.restler_static_string("%s"),' % t)
    L += ['    primitives.restler_static_string(" HTTP/1.1\\r\\n"),',
          '    primitives.restler_static_string("{"),',
          '    primitives.restler_static_string("""', '    "title":"""),',
          '    primitives.restler_fuzzable_string("fuzzstring", quoted=True),']
    for key in ['timeout', 'depth', 'owner_ref', 'kind']:
        L += ['    primitives.restler_static_string(""",', '    "%s":"""),' % key,
              '    primitives.restler_fuzzable_int("1"),']
    L += ['    primitives.restler_static_string(""",', '    "sub":{"page_size":"""),',      # nested: not matched
          '    primitives.restler_fuzzable_int("1"),',
          '    primitives.restler_static_string("}}"),', '])']
    return '\n'.join(L)


class V2(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.spec = os.path.join(self.tmp, 's.json'); wr(self.spec, json.dumps(BODY_SPEC))
        self.gram = os.path.join(self.tmp, 'g.py'); wr(self.gram, body_grammar())
        self.dic = os.path.join(self.tmp, 'd.json'); wr(self.dic, json.dumps({'restler_fuzzable_int': ['5']}))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def go(self, mode='scoped', **kw):
        return bi.run(Args(os.path.join(self.tmp, 'out_' + mode), self.spec, self.gram, self.dic, mode, **kw))

    def sel(self, rep):
        return {(d['loc'], d['param']): d['selected'] for d in rep['decisions']}

    # --- body + path --------------------------------------------------------------------
    def test_body_and_path_integers_are_indexed(self):
        other = bi.index_other_integers(BODY_SPEC)
        self.assertEqual({(k[2], k[3]) for k in other},
                         {('path', 'tid'), ('body', 'timeout'), ('body', 'depth'), ('body', 'owner_ref'),
                          ('body', 'kind'), ('body', 'page_size')})

    def test_scoped_body_rule_matches_query_rule(self):
        s = self.sel(self.go('scoped'))
        self.assertTrue(s[('body', 'depth')])          # declared bounds
        self.assertFalse(s[('body', 'timeout')])       # no bounds, name not pagination-like
        self.assertFalse(s[('body', 'owner_ref')])
        self.assertFalse(s[('body', 'kind')])          # enum
        self.assertFalse(s[('path', 'tid')])           # path ids are skipped by default

    def test_path_mode_opts_path_integers_in(self):
        s = self.sel(self.go('path'))
        self.assertTrue(s[('path', 'tid')])
        self.assertTrue(s[('body', 'depth')])

    def test_rule_variants(self):
        b, n = self.sel(self.go('bounds')), self.sel(self.go('name'))
        self.assertTrue(b[('body', 'depth')]);  self.assertFalse(n[('body', 'depth')])
        self.assertFalse(b[('body', 'timeout')]); self.assertFalse(n[('body', 'timeout')])

    def test_body_rewrite_is_unquoted_and_only_touches_selected_lines(self):
        rep = self.go('scoped')
        old, new = body_grammar().split('\n'), rd(os.path.join(self.tmp, 'out_scoped', 'grammar.py')).split('\n')
        changed = [i for i, (a, c) in enumerate(zip(old, new)) if a != c]
        self.assertEqual(len(changed), 1)
        self.assertIn('restler_custom_payload("bi_post_things_tid_items_depth_body", quoted=False)', new[changed[0]])
        cand = [d['candidates'] for d in rep['decisions'] if d.get('selected')][0]
        self.assertEqual(cand, ['5', '0', '-1', '1', '9', '10'])   # shared, generic boundaries, min, max, max+1
        compile(rd(os.path.join(self.tmp, 'out_scoped', 'grammar.py')), 'g.py', 'exec')

    def test_nested_field_without_a_matching_key_line_is_ignored_not_misattributed(self):
        rep = self.go('all')
        self.assertNotIn(('body', 'page_size'), self.sel(rep))      # key shares a line with "{": not matched
        self.assertTrue(self.sel(rep)[('body', 'timeout')])         # 'all' selects every body integer

    def test_off_is_identity_with_body_and_path(self):
        self.go('off')
        self.assertEqual(body_grammar(), rd(os.path.join(self.tmp, 'out_off', 'grammar.py')))

    def test_extremes_are_opt_in_and_recorded(self):
        plain = [d for d in self.go('scoped')['decisions'] if d.get('selected')][0]['candidates']
        ext = self.go('scoped', extremes='int32')
        c = [d for d in ext['decisions'] if d.get('selected')][0]['candidates']
        self.assertNotIn('2147483648', plain)
        self.assertIn('2147483648', c)
        self.assertEqual(ext['extremes'], 'int32')


class RealCommitsGrammar(unittest.TestCase):
    """The grammar compiled by MINER's compiler from the hand-authored Commits spec (A1)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_mode(self, mode):
        return bi.run(Args(os.path.join(self.tmp, mode), FULL_SPEC, FULL_GRAMMAR, FULL_DICT, mode))

    def test_counts_by_location(self):
        rep = self.run_mode('scoped')
        self.assertEqual(rep['integer_params_in_grammar'], 18)
        self.assertEqual(rep['decisions_by_location'],
                         {'query': dict(total=5, selected=4), 'body': dict(total=0, selected=0),
                          'path': dict(total=13, selected=0)})

    def test_selected_are_pagination_on_refs_and_discussions_only(self):
        rep = self.run_mode('scoped')
        got = sorted((d['endpoint'].split('/')[-1], d['param']) for d in rep['decisions'] if d.get('selected'))
        self.assertEqual(got, [('discussions', 'page'), ('discussions', 'per_page'), ('refs', 'page'), ('refs', 'per_page')])
        skipped = [d for d in rep['decisions'] if d['param'] == 'pipeline_id'][0]
        self.assertFalse(skipped['selected'])

    def test_path_mode_selects_all_path_ids_with_unique_tags(self):
        rep = self.run_mode('path')
        self.assertEqual(rep['decisions_by_location']['path'], dict(total=13, selected=13))
        tags = [d['tag'] for d in rep['decisions'] if d.get('selected')]
        self.assertEqual(len(tags), len(set(tags)))

    def test_off_is_identity_on_real_grammar(self):
        self.run_mode('off')
        self.assertEqual(rd(FULL_GRAMMAR), rd(os.path.join(self.tmp, 'off', 'grammar.py')))

    def test_rewritten_real_grammar_compiles_and_tags_resolve(self):
        self.run_mode('scoped')
        g = rd(os.path.join(self.tmp, 'scoped', 'grammar.py'))
        compile(g, 'grammar.py', 'exec')
        d = json.loads(rd(os.path.join(self.tmp, 'scoped', 'dict.json')))
        for tag in re.findall(r'restler_custom_payload\("([^"]+)"', g):
            self.assertIn(tag, d['restler_custom_payload'])


if __name__ == '__main__':
    unittest.main()
