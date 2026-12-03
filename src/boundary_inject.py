#!/usr/bin/env python3
"""boundary_inject.py -- schema-aware, per-parameter boundary-value injection for RESTler/MINER.

Assignment 3 prototype (CSEC 759).  Author: Andy D'Angelo (ajd9252).

WHAT IT DOES
  RESTler/MINER draw every integer query parameter from ONE shared dictionary entry
  (restler_fuzzable_int).  A boundary value such as 0 that is missing from that list is
  unreachable for every integer parameter at once, and adding it to the shared list sends it to
  parameters where it only produces 400 responses (for GitLab, min_access_level=0 -> 400).
  This tool is a pre-processing pass between `Restler compile` and `Restler fuzz`:

    1. read the Swagger/OpenAPI spec and index integer parameters (endpoint, method, name,
       enum/minimum/maximum);
    2. DECIDE per parameter whether boundary injection applies (rule below);
    3. derive a private candidate list = shared dictionary integers + boundary values
       (0, -1, and declared minimum-1 / minimum / maximum / maximum+1);
    4. rewrite the compiled grammar so that selected parameters use
       primitives.restler_custom_payload("<tag>") instead of primitives.restler_fuzzable_int(..),
       and add "<tag>": [candidates] under "restler_custom_payload" in the dictionary.

  The engine already supports restler_custom_payload (engine/primitives.py:1006,
  engine/core/requests.py:~610); NO engine patch is needed and the MINER tree is unchanged.

SELECTION RULE (mode "scoped", default)
  A parameter is selected iff
     type is integer  AND  it has no enum  AND
     ( its name looks like a pagination/size/count control   OR   the spec declares minimum/maximum ).
  mode "all"  : every integer query/body parameter without enum (ablation: scoping switched off).
  mode "off"  : nothing selected; outputs are byte-identical copies (identity check).
  mode "bounds": only parameters whose spec declares minimum/maximum (rule variant).
  mode "name" : only parameters whose name looks like pagination/size (rule variant).
  mode "path" : scoped + integer PATH parameters (ablation; path integers are normally object
                identifiers, so they are skipped by default and reported as skipped).

LOCATIONS HANDLED (v2)
  * query  : <name>=<fuzzable_int>                     (v1)
  * body   : JSON  "<name>": <fuzzable_int>            (v2; same rule as query parameters)
  * path   : /<fuzzable_int>/ aligned to {name}        (v2; skipped unless mode "path")

OPTIONAL, POST HOC  --extremes int32
  Adds 2147483647, 2147483648, -2147483648, -2147483649 to every selected parameter.  Must be
  reported as a post-hoc variant whenever it is added after seeing a result that motivates it.

KNOWN LIMITS (also stated in the report)
  * The name test is a heuristic.  A boundary-sensitive parameter with an unusual name and no
    declared bounds is not selected in scoped mode.
  * Integers inside JSON arrays of objects share the field name, so one decision applies to all
    occurrences of that name within an endpoint+method.
  * With MINER's max_combinations (engine_settings.json) only a sample of the Cartesian product
    is rendered per request, so longer candidate lists dilute each value.  The report records
    the size of the combination space so this is visible.
  * Body and path rewriting parse the compiled-grammar text format seen in the committed
    grammars; re-validate with a fresh compile if the RESTler version changes.

USAGE
  python3 boundary_inject.py --swagger spec.yaml --grammar grammar.py --dict dict.json \
       --out-dir OUT [--mode scoped|all|off|bounds|name|path] [--boundaries 0,-1] \
       [--extremes int32] [--settings engine_settings.json]
  Writes OUT/grammar.py, OUT/dict.json, OUT/inject_report.json, OUT/grammar.diff
"""
import argparse
import copy
import difflib
import hashlib
import json
import os
import re
import sys
import time

# --------------------------------------------------------------------------------------
# rule parameters (kept as module constants so tests and the report can point to them)
# --------------------------------------------------------------------------------------
PAGINATION_NAME_RE = re.compile(
    r'^(per_?page|page(_?(size|number|num|index))?|limit|offset|size|count|skip|take|top|'
    r'max_?results|page_?limit)$', re.IGNORECASE)
GENERIC_BOUNDARIES = ["0", "-1"]
EXTREMES = {'int32': ["2147483647", "2147483648", "-2147483648", "-2147483649"]}
MODES = ['scoped', 'all', 'off', 'bounds', 'name', 'path']

ENDPOINT_RE = re.compile(r'^#\s*Endpoint:\s*(?P<ep>\S+),\s*method:\s*(?P<m>\w+)')
STATIC_RE = re.compile(r'^(?P<ind>\s*)primitives\.restler_static_string\("(?P<n>[A-Za-z0-9_.\[\]-]+)="\)\s*,?\s*$')
INT_RE = re.compile(r'^(?P<ind>\s*)primitives\.restler_fuzzable_int\("(?P<d>-?\d+)"\)(?P<tail>\s*,?\s*)$')
# JSON body key: the compiled grammar ends a multi-line static string with   "name":""")
BODY_KEY_RE = re.compile(r'^\s*"(?P<n>[A-Za-z0-9_.\[\]-]+)":"""\)\s*,?\s*$')
METHOD_RE = re.compile(r'^\s*primitives\.restler_static_string\("(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS) "\)')
LIT_RE = re.compile(r'^\s*primitives\.restler_static_string\("(?P<t>[^"]*)"\)\s*,?\s*$')


# --------------------------------------------------------------------------------------
# step 1: schema index
# --------------------------------------------------------------------------------------
def load_spec(path):
    with open(path, encoding='utf-8') as f:
        text = f.read()
    if path.lower().endswith('.json'):
        return json.loads(text)
    try:
        import yaml
    except ImportError:
        sys.exit("PyYAML is required for YAML specs: pip install pyyaml (or supply a .json spec)")
    return yaml.safe_load(text)


def _resolve(spec, schema):
    """Follow a local $ref once (enough for parameter objects)."""
    if isinstance(schema, dict) and '$ref' in schema and schema['$ref'].startswith('#/'):
        node = spec
        for part in schema['$ref'][2:].split('/'):
            node = node[part]
        return node
    return schema


def index_integer_params(spec):
    """Return {(endpoint, method_lower, name): info} for integer query parameters."""
    idx = {}
    for path, item in (spec.get('paths') or {}).items():
        shared = item.get('parameters', []) or []
        for method, op in item.items():
            if method.lower() not in ('get', 'post', 'put', 'delete', 'patch', 'head', 'options'):
                continue
            for p in list(shared) + list(op.get('parameters', []) or []):
                p = _resolve(spec, p)
                if p.get('in') != 'query':
                    continue
                sch = p.get('schema', p)          # OpenAPI 3 nests type under schema
                if sch.get('type') != 'integer':
                    continue
                idx[(path, method.lower(), p['name'])] = dict(
                    endpoint=path, method=method.lower(), name=p['name'],
                    enum=sch.get('enum'), minimum=sch.get('minimum'), maximum=sch.get('maximum'),
                    default=sch.get('default'), required=bool(p.get('required', False)))
    return idx


def _walk_schema(spec, schema, out, endpoint, method, depth=0):
    """Collect integer properties of a (possibly nested) body schema into out[(ep, method, 'body', name)]."""
    schema = _resolve(spec, schema)
    if not isinstance(schema, dict) or depth > 6:
        return
    if schema.get('type') == 'integer':
        return
    for name, sub in (schema.get('properties') or {}).items():
        sub = _resolve(spec, sub)
        if not isinstance(sub, dict):
            continue
        if sub.get('type') == 'integer':
            out[(endpoint, method, 'body', name)] = dict(
                endpoint=endpoint, method=method, name=name, loc='body', enum=sub.get('enum'),
                minimum=sub.get('minimum'), maximum=sub.get('maximum'), default=sub.get('default'),
                required=name in (schema.get('required') or []))
        else:
            _walk_schema(spec, sub, out, endpoint, method, depth + 1)
    if schema.get('type') == 'array' or 'items' in schema:
        _walk_schema(spec, schema.get('items', {}), out, endpoint, method, depth + 1)


def index_other_integers(spec):
    """Integer PATH parameters and integer JSON-BODY fields: {(endpoint, method, loc, name): info}."""
    out = {}
    for path, item in (spec.get('paths') or {}).items():
        shared = item.get('parameters', []) or []
        for method, op in item.items():
            if method.lower() not in ('get', 'post', 'put', 'delete', 'patch', 'head', 'options'):
                continue
            m = method.lower()
            for p in list(shared) + list(op.get('parameters', []) or []):
                p = _resolve(spec, p)
                sch = p.get('schema', p)
                if p.get('in') == 'path' and sch.get('type') == 'integer':
                    out[(path, m, 'path', p['name'])] = dict(
                        endpoint=path, method=m, name=p['name'], loc='path', enum=sch.get('enum'),
                        minimum=sch.get('minimum'), maximum=sch.get('maximum'), default=sch.get('default'),
                        required=True)
                elif p.get('in') == 'body':
                    _walk_schema(spec, p.get('schema', {}), out, path, m)
            rb = _resolve(spec, op.get('requestBody', {}))          # OpenAPI 3
            for media in ((rb or {}).get('content') or {}).values():
                _walk_schema(spec, media.get('schema', {}), out, path, m)
    return out


def find_path_ints(lines):
    """Map grammar line index -> (endpoint, method, param name) for integer primitives that sit in a
    path segment whose OpenAPI template segment is {name}.  Alignment is from the END of the path,
    because the grammar also contains the basePath segments (api, v4) that the template lacks."""
    found, endpoint, method = {}, None, None
    i, n = 0, len(lines)
    while i < n:
        m = ENDPOINT_RE.match(lines[i])
        if m:
            endpoint, method = m.group('ep'), m.group('m').lower()
        if METHOD_RE.match(lines[i]) and endpoint:
            segs, cur, j = [], [], i + 1
            while j < n:
                ln = lines[j]
                lit = LIT_RE.match(ln)
                if lit and (lit.group('t').startswith(' HTTP') or lit.group('t') == '?'):
                    break
                if '" HTTP/' in ln:
                    break
                if lit and lit.group('t') == '/':
                    if cur:
                        segs.append(cur)
                    cur = []
                else:
                    cur.append((j, ln))
                j += 1
            if cur:
                segs.append(cur)
            tmpl = [s for s in endpoint.strip('/').split('/') if s]
            if len(segs) >= len(tmpl):
                for t, seg in zip(tmpl, segs[len(segs) - len(tmpl):]):
                    if t.startswith('{') and t.endswith('}') and len(seg) == 1 and INT_RE.match(seg[0][1]):
                        found[seg[0][0]] = (endpoint, method, t[1:-1])
            i = j
        i += 1
    return found


# --------------------------------------------------------------------------------------
# step 2: the decision rule
# --------------------------------------------------------------------------------------
def select_param(info, mode):
    """Return (selected: bool, reason: str)."""
    if mode == 'off':
        return False, 'mode=off'
    if info['enum']:
        return False, 'has enum (values are already enumerated)'
    if info.get('loc') == 'path':
        if mode == 'path':
            return True, 'mode=path (path integers opted in)'
        return False, 'path integer = object identifier; skipped (mode=path opts in)'
    if mode == 'all':
        return True, 'mode=all (scoping disabled)'
    has_bounds = info['minimum'] is not None or info['maximum'] is not None
    is_name = bool(PAGINATION_NAME_RE.match(info['name']))
    if mode == 'bounds':
        return (True, 'spec declares minimum/maximum') if has_bounds else (False, 'mode=bounds: no declared bounds')
    if mode == 'name':
        return (True, 'name matches pagination/size pattern') if is_name else (False, 'mode=name: name is not pagination/size-like')
    if has_bounds:
        return True, 'spec declares minimum/maximum'
    if is_name:
        return True, 'name matches pagination/size pattern'
    return False, 'no declared bounds and name is not pagination/size-like'


# --------------------------------------------------------------------------------------
# step 3: candidate derivation
# --------------------------------------------------------------------------------------
def derive_candidates(info, base_ints, boundaries=None, extremes=None):
    """Ordered, de-duplicated list of strings: shared dictionary ints first, then boundaries."""
    out, seen = [], set()

    def add(v):
        s = str(int(v)) if re.fullmatch(r'-?\d+', str(v)) else str(v)
        if s not in seen:
            seen.add(s); out.append(s)

    for v in base_ints:
        add(v)
    for v in (GENERIC_BOUNDARIES if boundaries is None else boundaries):
        add(v)
    lo, hi = info.get('minimum'), info.get('maximum')
    if lo is not None:
        add(lo - 1); add(lo)
    if hi is not None:
        add(hi); add(hi + 1)
    for v in (extremes or []):
        add(v)
    return out


def tag_for(info):
    loc = info.get('loc', 'query')
    return 'bi_%s_%s_%s%s' % (info['method'], re.sub(r'[^A-Za-z0-9]+', '_', info['endpoint']).strip('_'),
                              info['name'], '' if loc == 'query' else '_' + loc)


# --------------------------------------------------------------------------------------
# step 4: grammar rewrite
# --------------------------------------------------------------------------------------
def rewrite_grammar(grammar_text, idx, base_ints, mode, boundaries=None, other_idx=None, extremes=None):
    """idx: integer QUERY params (index_integer_params); other_idx: path/body ints (index_other_integers)."""
    other_idx = other_idx or {}
    lines = grammar_text.split('\n')
    out, decisions = list(lines), []
    path_ints = find_path_ints(lines)
    endpoint = method = None

    def decide(i_int, loc, name, info, why_missing):
        """i_int = 0-based index of the fuzzable_int line."""
        n = INT_RE.match(lines[i_int])
        dec = dict(line=i_int + 1, endpoint=endpoint, method=method, param=name, loc=loc)
        if info is None:
            dec.update(selected=False, reason=why_missing)
        else:
            sel, why = select_param(info, mode)
            dec.update(selected=sel, reason=why)
            if sel:
                tag = tag_for(info)
                cands = derive_candidates(info, base_ints, boundaries, extremes)
                out[i_int] = '%sprimitives.restler_custom_payload("%s", quoted=False)%s' % (
                    n.group('ind'), tag, n.group('tail'))
                dec.update(tag=tag, candidates=cands, original=lines[i_int].strip())
        decisions.append(dec)

    for i in range(len(lines)):
        m = ENDPOINT_RE.match(lines[i])
        if m:
            endpoint, method = m.group('ep'), m.group('m').lower()
        if i in path_ints:
            ep, mt, name = path_ints[i]
            decide(i, 'path', name, other_idx.get((ep, mt, 'path', name)),
                   'integer in grammar but not an integer path param in spec')
            continue
        if i + 1 >= len(lines) or not INT_RE.match(lines[i + 1]):
            continue
        s = STATIC_RE.match(lines[i])
        if s:                                                   # query:  "<name>="  then fuzzable_int
            name = s.group('n')
            decide(i + 1, 'query', name, idx.get((endpoint, method, name)),
                   'integer in grammar but not an integer query param in spec')
            continue
        b = BODY_KEY_RE.match(lines[i])
        if b:                                                   # body:   "<name>":  then fuzzable_int
            name = b.group('n')
            decide(i + 1, 'body', name, other_idx.get((endpoint, method, 'body', name)),
                   'integer in grammar but not an integer body field in spec')
    decisions.sort(key=lambda d: d['line'])
    return '\n'.join(out), decisions


# --------------------------------------------------------------------------------------
# bookkeeping helpers
# --------------------------------------------------------------------------------------
def _read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def _write(path, text):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def sha256(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def combination_space(grammar_text, dictionary, decisions):
    """Rough size of the Cartesian product per request (engine renders only max_combinations of it)."""
    sizes = {'restler_fuzzable_int': len(dictionary.get('restler_fuzzable_int', [])) or 1,
             'restler_fuzzable_bool': len(dictionary.get('restler_fuzzable_bool', [])) or 1,
             'restler_fuzzable_string': len(dictionary.get('restler_fuzzable_string', [])) or 1,
             'restler_fuzzable_number': len(dictionary.get('restler_fuzzable_number', [])) or 1,
             'restler_fuzzable_datetime': len(dictionary.get('restler_fuzzable_datetime', [])) + 2 or 1,
             'restler_fuzzable_uuid4': len(dictionary.get('restler_fuzzable_uuid4', [])) or 1}
    tags = {d['tag']: len(d['candidates']) for d in decisions if d.get('selected')}
    result, cur, prod = {}, None, 1
    for line in grammar_text.split('\n'):
        m = ENDPOINT_RE.match(line)
        if m:
            if cur: result[cur] = prod
            cur, prod = '%s %s' % (m.group('m').upper(), m.group('ep')), 1
            continue
        for prim, n in sizes.items():
            if 'primitives.%s(' % prim in line:
                prod *= n
        c = re.search(r'restler_custom_payload\("([^"]+)"', line)
        if c and c.group(1) in tags:
            prod *= tags[c.group(1)]
    if cur: result[cur] = prod
    return result


def run(args):
    t0 = time.perf_counter()
    spec = load_spec(args.swagger)
    grammar = _read(args.grammar)
    dictionary = json.loads(_read(args.dict))
    base_ints = dictionary.get('restler_fuzzable_int', [])
    idx = index_integer_params(spec)
    other_idx = index_other_integers(spec)
    extremes_name = getattr(args, 'extremes', None)
    extremes = EXTREMES[extremes_name] if extremes_name else None

    boundaries = None if args.boundaries is None else [b for b in args.boundaries.split(',') if b != '']
    new_grammar, decisions = rewrite_grammar(grammar, idx, base_ints, args.mode, boundaries,
                                             other_idx=other_idx, extremes=extremes)

    new_dict = copy.deepcopy(dictionary)
    payload = new_dict.setdefault('restler_custom_payload', {})
    for d in decisions:
        if d.get('selected'):
            if d['tag'] in payload and payload[d['tag']] != d['candidates']:
                sys.exit('tag collision for %s' % d['tag'])
            payload[d['tag']] = d['candidates']

    os.makedirs(args.out_dir, exist_ok=True)
    gpath, dpath = os.path.join(args.out_dir, 'grammar.py'), os.path.join(args.out_dir, 'dict.json')
    _write(gpath, new_grammar)
    _write(dpath, json.dumps(new_dict, indent=2))
    diff = ''.join(difflib.unified_diff(grammar.splitlines(True), new_grammar.splitlines(True),
                                        'grammar.py (compiled)', 'grammar.py (boundary_inject)'))
    _write(os.path.join(args.out_dir, 'grammar.diff'), diff)

    max_comb = None
    if args.settings and os.path.exists(args.settings):
        max_comb = json.loads(_read(args.settings)).get('max_combinations')
    elapsed = time.perf_counter() - t0
    report = dict(
        tool='boundary_inject.py', mode=args.mode, boundaries=boundaries if boundaries is not None else GENERIC_BOUNDARIES,
        extremes=extremes_name,
        inputs=dict(swagger=args.swagger, grammar=args.grammar, dict=args.dict,
                    grammar_sha256=sha256(grammar), swagger_sha256=sha256(_read(args.swagger))),
        outputs=dict(grammar_sha256=sha256(new_grammar), dict_sha256=sha256(json.dumps(new_dict, indent=2))),
        preprocessing_seconds=round(elapsed, 6),
        integer_params_in_spec=len(idx) + len(other_idx),
        integer_params_in_grammar=len(decisions),
        decisions_by_location={loc: dict(total=sum(1 for d in decisions if d['loc'] == loc),
                                         selected=sum(1 for d in decisions if d['loc'] == loc and d.get('selected')))
                               for loc in ('query', 'body', 'path')},
        selected=sum(1 for d in decisions if d.get('selected')),
        decisions=decisions,
        combination_space_before=combination_space(grammar, dictionary, []),
        combination_space_after=combination_space(new_grammar, new_dict, decisions),
        engine_max_combinations=max_comb)
    _write(os.path.join(args.out_dir, 'inject_report.json'), json.dumps(report, indent=2))
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--swagger', required=True)
    ap.add_argument('--grammar', required=True, help='compiled grammar.py')
    ap.add_argument('--dict', required=True, help='dictionary used for compile/fuzz')
    ap.add_argument('--out-dir', required=True)
    ap.add_argument('--mode', choices=MODES, default='scoped')
    ap.add_argument('--boundaries', default=None,
                    help='comma list replacing the generic boundaries (default 0,-1); e.g. "-1" for the no-zero ablation')
    ap.add_argument('--extremes', choices=sorted(EXTREMES), default=None,
                    help='POST HOC variant: also offer type-width extremes (int32)')
    ap.add_argument('--settings', help='engine_settings.json (only to record max_combinations)')
    rep = run(ap.parse_args(argv))
    print('mode=%s selected=%d/%d integer params  preprocessing=%.4fs' % (
        rep['mode'], rep['selected'], rep['integer_params_in_grammar'], rep['preprocessing_seconds']))
    for d in rep['decisions']:
        print('  %-5s %-17s %-4s %s (%s)' % (d['loc'], d['param'], 'YES' if d['selected'] else 'no',
                                             d.get('candidates', ''), d['reason']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
