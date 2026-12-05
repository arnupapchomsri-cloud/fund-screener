"""Fake SEC API with made-up funds, shaped like the published v2 response schema. For testing only."""
import datetime as dt, json, math, random
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

TODAY = dt.date.today()
MASTERS = ["", "", "Example World Equity ETF", "Example Global Income Fund Class I (acc) USD"]
FUNDS = []
for i in range(40):
    pid, classes = f"M{i:04d}_2550", (["main"] if i % 3 else [f"DEMO{i:02d}-A", f"DEMO{i:02d}-D"])
    FUNDS.append((pid, f"DEMO{i:02d}", classes, MASTERS[i % 4]))
DAYS = [TODAY - dt.timedelta(d) for d in range(1500, 0, -1)]
DAYS = [d for d in DAYS if d.weekday() < 5]
NAV = {}
for n, (pid, _, classes, _m) in enumerate(FUNDS):
    for c in classes:
        rnd, v, s = random.Random(n * 7 + len(c)), 10.0, {}
        for d in DAYS:
            v *= math.exp(rnd.gauss(0.0002, 0.002 + (n % 5) * 0.002))
            s[d] = round(v, 4)
        NAV[(pid, c)] = s


def items(path, q):
    def per_fund(fn):
        return [r for f in FUNDS for r in fn(*f)]
    base = {"start_date": (TODAY - dt.timedelta(40)).isoformat()}
    if path.endswith("general-info/profiles"):
        return per_fund(lambda pid, a, cs, m: [{"proj_id": pid, "proj_abbr_name": a, "proj_name_en": f"Demo {'Technology ' if m else ''}Fund {a}",
            "proj_name_th": f"กองทุนทดสอบ {a}", "comp_name_en": f"DEMO{int(a[4:]) % 3} ASSET MANAGEMENT COMPANY LIMITED", "fund_status": "Registered",
            "policy_desc": "ตราสารทุน" if int(a[4:]) % 2 else "ตราสารหนี้", "invest_country_flag": "1" if m else "3", "proj_retail_type": "R",
            "management_style": "AM", "feederfund_master_fund": m, "fund_class_name": c, "investment_policy_desc": "<p>นโยบายทดสอบ</p>"} for c in cs])
    if path.endswith("specifications"):
        return []
    if path.endswith("daily-info/nav"):
        a, b = dt.date.fromisoformat(q["start_nav_date"]), dt.date.fromisoformat(q["end_nav_date"])
        return [{"proj_id": p, "fund_class_name": c, "nav_date": d.isoformat(), "last_val": s[d], "net_asset": 1e8 + int(p[1:5]) * 1e7}
                for (p, c), s in NAV.items() for d in (a + dt.timedelta(i) for i in range((b - a).days + 1)) if d in s]
    if path.endswith("dividend-history"):
        return [{"proj_id": p, "class_abbr_name": c, "book_close_date": DAYS[i].isoformat() + "T12:00:00Z", "dividend_value": 0.2}
                for p, a, cs, _ in FUNDS for c in cs if c.endswith("-D") for i in range(100, len(DAYS), 250)]
    if path.endswith("factsheet/fees"):
        return per_fund(lambda pid, a, cs, m: [dict(base, proj_id=pid, fund_class_name=c, fee_type_desc="Total Fee", rate=2.0, actual_value=0.5 + int(a[4:]) % 4 * .4) for c in cs])
    if path.endswith("factsheet/performance"):
        return per_fund(lambda pid, a, cs, m: [dict(base, proj_id=pid, fund_class_name=c, performance_type_desc="ผลตอบแทนกองทุนรวม", reference_period="1 year", performance_value="4.2") for c in cs])
    if path.endswith("risk-spectrum"):
        return [dict(base, proj_id=p, risk_spectrum="RS6") for p, *_ in FUNDS]
    if path.endswith("asset-allocation"):
        return per_fund(lambda pid, a, cs, m: [dict(base, proj_id=pid, asset_name="หุ้นสามัญ", asset_ratio=95.0), dict(base, proj_id=pid, asset_name="เงินฝาก", asset_ratio=5.0)])
    if path.endswith("top5-holdings"):
        return [dict(base, proj_id=p, asset_name="<img src=x onerror=alert(1)> บมจ.ทดสอบ", asset_ratio=9.0) for p, *_ in FUNDS]
    if path.endswith("outstanding/portfolio"):
        return [{"proj_id": p, "period": "202610", "as_of_date": "2026-10-30", "assetliab_desc": "หุ้นสามัญ", "issue_code": s, "percent_nav": 10.0 - k}
                for p, a, cs, m in FUNDS if not m for k, s in enumerate(["AAA", "BBB", "CCC"])]
    if path.endswith("benchmarks"):
        return [dict(base, proj_id=p, group_seq=1, benchmark="SET TRI") for p, *_ in FUNDS]
    return []


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        rows, start, size = items(u.path, q), int(q.get("next_cursor", 0)), int(q.get("page_size", 100))
        body = json.dumps({"items": rows[start:start + size], "next_cursor": str(start + size) if start + size < len(rows) else ""}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8765), H).serve_forever()
