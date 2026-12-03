#!/usr/bin/env python3
"""Print shell exports for a held-out family's trigger definition:  eval "$(python3 scripts/trigger_env.py Hc)" """
import csv, os, shlex, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for r in csv.DictReader(open(os.path.join(ROOT, 'cases/heldout/triggers.csv'))):
    if r['family'] == sys.argv[1]:
        print('export TRIGGER_BUG=custom TRIGGER_ENDPOINT=%s TRIGGER_REGEX=%s' % (shlex.quote(r['endpoint']), shlex.quote(r['regex'])))
        sys.exit(0)
sys.exit('no trigger definition for family %s' % sys.argv[1])
