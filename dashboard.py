"""Serve the latest saved research results in Cloud Shell Web Preview."""
import html
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        result = json.loads(Path('latest-targets.json').read_text())
        names = {'XLE':'Energy','XLV':'Healthcare','XLB':'Materials','XLK':'Technology',
                 'XLF':'Financials','XLI':'Industrials','XLP':'Consumer Staples',
                 'XLY':'Consumer Discretionary','XLC':'Communication Services',
                 'XLRE':'Real Estate','XLU':'Utilities','CASH':'Cash'}
        weights = ''.join(f'<div class="allocation"><div><b>{html.escape(t)}</b> · {names[t]}</div>'
            f'<strong>{w:.2%}</strong><div class="track"><span style="width:{w*100:.3f}%"></span></div></div>'
            for t,w in result['weights'].items())
        rows = ''.join('<tr>'+f'<td><b>{html.escape(f["ticker"])}</b></td>'+
            f'<td>{f["momentum_12_1"]:.2%}</td><td>{f["inv_volatility"]:.2f}</td>'+
            f'<td>{f["trend_200d"]:.2%}</td><td>{f["composite_score"]:.3f}</td>'+
            f'<td>{"Qualified" if f["is_qualified"] else "Below trend"}</td></tr>'
            for f in sorted(result['factors'],key=lambda f:f['composite_score'],reverse=True))
        page = '''<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sector Momentum</title><style>
body{font:16px system-ui;background:#f3f5fa;color:#17233b;margin:0}main{max-width:1100px;margin:50px auto;padding:0 24px}
small{color:#62718a}h1{font-size:40px;letter-spacing:-1.5px;margin-bottom:8px}h2{font-size:21px}
.badge{display:inline-block;background:#e1e9ff;color:#3554a2;padding:8px 12px;border-radius:20px;font-size:13px}
.card{background:white;padding:26px;border:1px solid #e0e5ee;border-radius:16px;margin:24px 0}
.allocation{display:grid;grid-template-columns:1fr auto;gap:12px;margin:22px 0}.track{grid-column:1/3;background:#edf1f8;height:9px;border-radius:8px}.track span{display:block;background:#526ddb;height:9px;border-radius:8px}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:14px 8px;border-bottom:1px solid #edf0f6}th{color:#62718a;font-weight:500}.scroll{overflow:auto}p{line-height:1.6}
</style></head><body><main><small>UCONN · RESEARCH PROJECT</small><h1>Sector Momentum</h1>
<p>Monthly sector rotation based on the professor’s multifactor baseline.</p><span class="badge">DRY RUN · No orders submitted</span>
<div class="card"><small>COMPLETED MARKET SESSION</small><h2>AS_OF</h2><p>11 sector ETFs · 12–1 momentum · 60-day inverse volatility · 200-day trend filter</p></div>
<div class="card"><h2>Target allocation</h2>WEIGHTS</div><div class="card"><h2>Sector rankings</h2><div class="scroll"><table><thead><tr><th>ETF</th><th>12–1 momentum</th><th>Inverse volatility</th><th>200-day trend</th><th>Score</th><th>Eligibility</th></tr></thead><tbody>ROWS</tbody></table></div></div>
<p><small>Saved research output; refresh the pipeline to update these values. This is a Cloud Shell preview, not a permanent deployment. Scores are signals, not return forecasts.</small></p></main></body></html>'''
        payload=page.replace('AS_OF',html.escape(result['as_of'])).replace('WEIGHTS',weights).replace('ROWS',rows).encode()
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Content-Length',str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

if __name__ == '__main__':
    HTTPServer(('0.0.0.0',8080),Handler).serve_forever()
