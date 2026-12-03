#!/usr/bin/env python3
"""Local stub REST server for the scaling study (stdlib only).

GET /api/v4/items?p1=..&p2=..&..&pN=..   (N integer query parameters, declared range [min, max])
  * 500 iff the TARGET parameter equals trigger_value (0) AND every other supplied parameter is in range
        -> the planted boundary defect (reachable only if 0 is offered for the target parameter)
  * 400 if any supplied parameter is out of range or not an integer
        -> models input validation that MASKS the defect, like GitLab's min_access_level=0 -> 400
  * 200 otherwise
GET /api/v4/version  -> 200 (health check)        GET /api/v4/_stats -> request/status counters (for validation)
Config (JSON): {"names": ["p1",...], "min": 1, "max": 1000, "target": "pN", "trigger_value": 0}
Usage: python3 stub_server.py --config cases/scaling/stub_n3.json [--port 8099]"""
import argparse, json, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs


def classify(cfg, query):
    """HTTP status for a parsed query string {name: [values]}."""
    vals = {}
    for name in cfg['names']:
        if name not in query:
            continue                                   # omitted parameters are optional
        try:
            vals[name] = int(query[name][0])
        except ValueError:
            return 400
    in_range = {k: cfg['min'] <= v <= cfg['max'] for k, v in vals.items()}
    others_ok = all(ok for k, ok in in_range.items() if k != cfg['target'])
    if vals.get(cfg['target']) == cfg['trigger_value'] and others_ok:
        return 500
    return 200 if all(in_range.values()) else 400


def make_handler(cfg, stats, lock):
    class H(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a):
            pass

        def _send(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == '/api/v4/version':
                return self._send(200, {'version': 'stub'})
            if u.path == '/api/v4/_stats':
                with lock:
                    return self._send(200, dict(stats))
            if u.path != '/api/v4/items':
                return self._send(404, {'message': '404 Not Found'})
            code = classify(cfg, parse_qs(u.query, keep_blank_values=True))
            with lock:
                stats['total'] += 1
                stats[str(code)] = stats.get(str(code), 0) + 1
            self._send(code, {'message': {200: 'ok', 400: 'bad request', 500: '500 Internal Server Error'}[code]})
    return H


def serve(cfg, port=8099, host='127.0.0.1'):
    stats, lock = {'total': 0}, threading.Lock()
    srv = ThreadingHTTPServer((host, port), make_handler(cfg, stats, lock))
    srv.daemon_threads = True
    return srv, stats


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--config', required=True); ap.add_argument('--port', type=int, default=8099)
    a = ap.parse_args()
    srv, _ = serve(json.load(open(a.config)), a.port)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)
