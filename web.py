"""Small loopback-only browser UI. No credentials, persistence or telephony."""
import json
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
from agent import ROOT, run_offline, build_graph
from demo import seed, simulate


class Handler(BaseHTTPRequestHandler):
    def respond(self, data, mime='application/json'):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(200)
        self.send_header('Content-Type', mime+'; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/':
            self.respond((ROOT/'index.html').read_bytes(), 'text/html')
        elif self.path == '/batch':
            self.respond(dict(simulate(engine), engine=mode))
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != '/call' or self.headers.get_content_type() != 'application/json':
            return self.send_error(400)
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 8192:
                return self.send_error(413)
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                return self.send_error(400)
            fields = {k:str(payload.get(k,'')) for k in ('key','reply','question')}
        except ValueError:
            return self.send_error(400)
        self.respond(engine(dict(visit=seed()[0], schedule=seed(), **fields)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args()
    engine = run_offline if args.offline else build_graph().invoke
    mode = 'Offline rules' if args.offline else 'LangGraph'
    print('Open http://127.0.0.1:8765', flush=True)
    HTTPServer(('127.0.0.1', 8765), Handler).serve_forever()

