"""Read-only public dashboard. Only the private scheduled job can publish results."""
import json
import logging
import math
import os
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from google.cloud import storage
from market_schedule import latest_completed_session

ROOT = Path(__file__).resolve().parent
_cache = {'data': None, 'until': 0}
_lock = threading.Lock()


def validate_result(data):
    datetime.strptime(data['as_of'], '%Y-%m-%d')
    if data['mode'] != 'DRY_RUN' or len(data['factors']) != 11:
        raise ValueError('Invalid result schema')
    weights = data['weights']
    if any(not isinstance(v, (float, int)) or not math.isfinite(v) or v < 0 for v in weights.values()):
        raise ValueError('Invalid weights')
    if abs(sum(weights.values()) - 1) > 1e-6:
        raise ValueError('Weights must sum to one')
    return data


def load_result():
    with _lock:
        if time.monotonic() < _cache['until']:
            return dict(_cache['data'])
        if os.getenv('RESULTS_BUCKET'):
            blob = storage.Client().bucket(os.environ['RESULTS_BUCKET']).blob('latest.json')
            result = validate_result(json.loads(blob.download_as_text()))
        else:
            fallback = ROOT.parent/'latest-targets.json'
            if not fallback.exists():
                fallback = ROOT/'latest-targets.json'
            result = validate_result(json.loads(fallback.read_text()))
        _cache.update(data=result, until=time.monotonic()+60)
        return dict(result)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split('?')[0]
        if path == '/healthz':
            return self.respond(b'ok', 'text/plain')
        if path == '/api/backtest' and os.getenv('BACKTEST_RESULTS_FILE'):
            try:
                result = json.loads(Path(os.environ['BACKTEST_RESULTS_FILE']).read_text())
                preview = {key: result[key] for key in ('cost_bps', 'metrics', 'equity_curve')}
                preview['rebalance_count'] = len(result['rebalances'])
                return self.respond(json.dumps(preview, allow_nan=False).encode(), 'application/json')
            except (OSError, KeyError, TypeError, ValueError):
                logging.exception('Unable to load backtest preview')
                return self.respond(b'{"error":"Backtest results are unavailable."}', 'application/json', 503)
        if path == '/api/results':
            try:
                result = load_result()
                result['expected_session'] = str(latest_completed_session())
                result['stale'] = result['as_of'] < result['expected_session']
                return self.respond(json.dumps(result, allow_nan=False).encode(), 'application/json')
            except Exception:
                logging.exception('Unable to load results')
                return self.respond(b'{"error":"Results are temporarily unavailable. Please try again shortly."}', 'application/json', 503)
        if path == '/rate-study.json':
            return self.respond((ROOT/'rate-study.json').read_bytes(), 'application/json')
        if path in ('/', '/index.html'):
            return self.respond((ROOT/'index.html').read_bytes(), 'text/html; charset=utf-8')
        self.send_error(404)

    def respond(self, payload, content_type, status=200):
        self.send_response(status)
        self.send_header('Content-Type',content_type)
        self.send_header('Content-Length',str(len(payload)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        self.wfile.write(payload)


if __name__ == '__main__':
    host = os.environ.get('HOST', '0.0.0.0')
    ThreadingHTTPServer((host, int(os.environ.get('PORT','8080'))), Handler).serve_forever()
