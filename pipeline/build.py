"""Turn the raw files into the static website in site/."""
import datetime as dt, json, re, shutil
from array import array
from collections import Counter
import store, metrics, classify
from store import cls_name, num, ROOT

SITE = ROOT / "site"
ASSET = {"ตราสารทุน": "Equity", "ตราสารหนี้": "Fixed income", "ผสม": "Mixed", "ทรัพย์สินทางเลือก": "Alternative"}
STYLE = {"AM": "Active", "AN": "Active", "PM": "Index", "PN": "Index", "BH": "Buy & hold", "SM": "Structured"}
PERF = {"ผลตอบแทนกองทุนรวม": "fund", "ผลตอบแทนตัวชี้วัด": "bm", "ค่าเฉลี่ยในกลุ่มเดียวกัน": "peer",
        "ความผันผวนของกองทุนรวม": "sd"}
TAX = ("ThaiESGX", "ThaiESG", "SSF", "RMF", "LTF")


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")


def config(name, default):
    p = ROOT / "config" / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def group(rows):
    out = {}
    for r in rows:
        out.setdefault(r.get("proj_id"), []).append(r)
    return out


def for_class(rows, cls):
    """Rows for one share class, falling back to fund-level rows."""
    mine = [r for r in rows if cls_name(r.get("fund_class_name")) == cls]
    return mine or [r for r in rows if cls_name(r.get("fund_class_name")) == "main"]


def plain(html, limit=600):
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>|&nbsp;", " ", html or "")).strip()
    return t if len(t) <= limit else t[:limit] + "…"


def hedge_of(text, domestic):
    """Rough reading of the free-text FX policy; the fund page shows the original wording."""
    t = (text or "").strip().lower()
    if domestic or not t or t == "-":
        return ""
    for label, words in (("Unhedged", ("ไม่ป้องกัน", "ไม่มีการป้องกัน", "unhedge", "not hedge")),
                         ("Discretionary", ("ดุลยพินิจ", "ดุลพินิจ", "discretion")),
                         ("Fully hedged", ("ทั้งหมด", "เกือบทั้งหมด", "fully", "all of")),
                         ("Partial", ("บางส่วน", "ไม่น้อยกว่า", "partial", "at least"))):
        if any(w in t for w in words):
            return label
    return "Other"


def tax_of(profile, cls, abbr):
    text = f"{profile.get('fund_class_tax_incentive_type') or ''} {cls} {abbr}".upper().replace(" ", "").replace("-", "")
    return next((t for t in TAX if t.upper() in text), "")


def load_history():
    hist = {}
    for year in store.nav_years():
        for (pid, cls, date), (nav, aum) in sorted(store.load_nav_year(year).items()):
            h = hist.get((pid, cls))
            if h is None:
                h = hist[(pid, cls)] = [array("i"), array("d"), None]
            h[0].append(dt.date.fromisoformat(date).toordinal())
            h[1].append(float(nav))
            if aum:
                h[2] = float(aum)
    return hist


def build():
    prof = store.load("profiles")
    if not prof:
        raise SystemExit("No data yet: run pipeline/fetch.py first.")
    fs = store.load("factsheet", {})
    F = {k: group(v) for k, v in fs.items()}
    divs, divcount = {}, Counter()
    for r in store.load("dividends", []):
        d, v = (r.get("book_close_date") or "")[:10], num(r.get("dividend_value"))
        if r.get("proj_id") and d and v and v > 0:
            key = (r["proj_id"], cls_name(r.get("class_abbr_name")))
            divs.setdefault(key, {})[dt.date.fromisoformat(d).toordinal()] = v
    port = store.load("portfolio", {})
    hist = load_history()
    specs = {}
    for s in prof.get("specs", []):
        specs.setdefault((s.get("proj_id"), cls_name(s.get("fund_class_name"))), set()).add(s.get("spec_code"))
    over = config("overrides.json", {})
    masters = config("masters.json", {})

    schemes = {}
    for r in prof["rows"]:
        if r.get("proj_id") and r.get("fund_status") == "Registered":
            schemes.setdefault(r["proj_id"], {}).setdefault(cls_name(r.get("fund_class_name")), r)

    if SITE.exists():
        shutil.rmtree(SITE)
    shutil.copytree(ROOT / "web", SITE)
    (SITE / ".nojekyll").touch()

    table, todo = [], {}
    latest_day = max((h[0][-1] for h in hist.values()), default=0)
    for pid, classes in sorted(schemes.items()):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", pid):
            continue
        first = next(iter(classes.values()))
        abbr = (first.get("proj_abbr_name") or pid).strip()
        master = (first.get("feederfund_master_fund") or "").strip()
        if master in ("-", "ไม่มี"):
            master = ""
        mkey = classify.master_key(master)
        regions, themes = classify.tags(first.get("proj_name_en"), abbr, first.get("proj_name_th"), master)
        if not regions and str(first.get("invest_country_flag")) == "3":
            regions = ["Thailand"]
        o = over.get(abbr, {})
        regions, themes = o.get("region", regions), o.get("theme", themes)
        bms = [b.get("benchmark", "").strip() for b in sorted(F.get("benchmarks", {}).get(pid, []),
               key=lambda x: x.get("group_seq") or 0)]
        risk = next((r.get("risk_spectrum") for r in F.get("risk", {}).get(pid, []) if r.get("risk_spectrum")), "")
        alloc = [[r.get("asset_name"), num(r.get("asset_ratio"))] for r in F.get("alloc", {}).get(pid, [])]
        top5 = [[r.get("asset_name"), num(r.get("asset_ratio"))] for r in F.get("top5", {}).get(pid, [])]
        pf = port.get(pid, {})
        full = sorted((x for x in pf.get("rows", []) if x[4] is not None), key=lambda x: -x[4])
        detail = {"policy": plain(first.get("investment_policy_desc")), "fxPolicy": first.get("exchange_rate_protection_policy") or "",
                  "benchmarks": [b for b in bms if b], "alloc": alloc, "top": top5,
                  "portfolio": {"asof": pf.get("asof"), "rows": full[:60], "count": len(full)}, "classes": {}}
        scheme_rows = []
        for n, (cls, p) in enumerate(sorted(classes.items())):
            key = f"{pid}.{n}"
            h = hist.get((pid, cls))
            payouts = divs.get((pid, cls)) or (divs.get((pid, "main")) if len(classes) == 1 else None) or {}
            codes = specs.get((pid, cls), set()) | specs.get((pid, "main"), set())
            pol = for_class(F.get("divpolicy", {}).get(pid, []), cls)
            pays = bool(payouts) or any(str(x.get("dividend_policy")).upper() == "Y" for x in pol)
            row = {"k": key, "pid": pid, "code": abbr if cls == "main" else cls, "sch": abbr, "cls": cls,
                   "n": first.get("proj_name_en") or "", "nth": first.get("proj_name_th") or "",
                   "amc": re.sub(r"\s*(ASSET MANAGEMENT|SECURITIES|COMPANY|PUBLIC|LIMITED)\b", "", first.get("comp_name_en") or "").strip(),
                   "asset": ASSET.get(first.get("policy_desc"), "Other"), "style": STYLE.get(first.get("management_style"), "Other"),
                   "region": regions, "theme": themes, "risk": risk, "tax": tax_of(p, cls, abbr),
                   "div": "Dividend" if pays else "Accumulating", "retail": first.get("proj_retail_type") not in ("A", "B", "F", "H", "N", "V", "X"),
                   "hedge": hedge_of(first.get("exchange_rate_protection_policy"), str(first.get("invest_country_flag")) == "3"),
                   "feeder": bool(master), "master": master, "mkey": mkey, "bm": " + ".join(detail["benchmarks"])[:200],
                   "etf": bool(codes & {"ETF", "ETFLI"})}
            cd = {"isin": p.get("fund_class_isin_code") or "", "who": plain(p.get("fund_class_description"), 200)}
            fees = {}
            for x in for_class(F.get("fees", {}).get(pid, []), cls):
                desc = (x.get("fee_type_desc") or "").lower()
                for word, k in (("total", "ter"), ("management", "mgmt"), ("front", "front"), ("back", "back")):
                    if word in desc:
                        fees[k] = [num(x.get("actual_value")), num(x.get("rate"))]
                        break
            cd["fees"] = fees
            row["ter"] = (fees.get("ter") or [None])[0]
            perf = {}
            for x in for_class(F.get("performance", {}).get(pid, []), cls):
                kind = PERF.get((x.get("performance_type_desc") or "").strip())
                if kind:
                    perf.setdefault(kind, {})[x.get("reference_period")] = num(x.get("performance_value"))
                    cd["perfAsof"] = x.get("start_date")
            for period, value in list(perf.get("fund", {}).items()):   # 0.00 with no volatility = too young
                if value == 0 and not perf.get("sd", {}).get(period):
                    for kind in perf.values():
                        kind.pop(period, None)
            cd["official"] = perf
            st = for_class(F.get("statistics", {}).get(pid, []), cls)
            if st:
                cd["stats"] = {k: st[0].get(k) for k in ("sharpe_ratio", "alpha", "beta", "tracking_error", "maximum_drawdown",
                                                         "fx_hedging", "portfolio_turnover_ratio", "portfolio_duration_period")}
            url = for_class(F.get("urls", {}).get(pid, []), cls)
            if url:
                cd["factsheet"] = next((u for u in (url[0].get("pdf_factsheet"), url[0].get("amc_url_factsheet"))
                                        if str(u).startswith("https://")), "")
            if h:
                days, navs, aum = h
                if pays and not payouts:
                    # The dividend feed sometimes files payouts under a sibling class name (e.g. HIDIV-D for HIDIV-SSF).
                    # Borrow them only when that brings our 1-year return clearly closer to the AMC's own figure.
                    try:
                        borrowed = metrics.borrow_payouts(days, navs, perf.get("fund", {}), cd.get("perfAsof"),
                                                          {c: v for (q, c), v in divs.items() if q == pid and c != cls})
                    except Exception as e:                 # never let a repair break the build
                        print(f"  payout repair skipped for {pid}/{cls}: {e!r}")
                        borrowed = None
                    if borrowed:
                        payouts = borrowed[1]
                        cd["divFrom"] = borrowed[0]
                idx = metrics.total_return_index(days, navs, payouts)
                m = metrics.compute(days, idx)
                # AMC sometimes files 0.00 for 1 year while the fund is clearly older (e.g. SW-A); drop that placeholder.
                for period, value in list(perf.get("fund", {}).items()):
                    if value == 0 and metrics._one_year({period: value}) is not None and abs(m.get("y1") or 0) > 5:
                        for kind in perf.values():
                            kind.pop(period, None)
                jumps = sum(1 for i in range(1, len(idx)) if abs(idx[i] / idx[i - 1] - 1) > 0.35)
                row.update(m)
                row.update(nav=round(navs[-1], 4), date=dt.date.fromordinal(days[-1]).isoformat(), aum=aum,
                           old=latest_day - days[-1] > 14, jump=jumps > 0, nodiv=pays and not payouts, divfix=bool(cd.get("divFrom")))
                dump(SITE / "data" / "h" / f"{key}.json",
                     {"d0": days[0], "d": [days[i] - days[i - 1] for i in range(1, len(days))],
                      "nav": [round(v, 4) for v in navs],
                      "tri": [round(v, 4) for v in idx] if payouts else None})
                cd["dividends"] = [[dt.date.fromordinal(d).isoformat(), v] for d, v in sorted(payouts.items())][-20:]
            detail["classes"][cls] = cd
            scheme_rows.append(row)
        primary = max(scheme_rows, key=lambda r: (r.get("date", "") > "", not r.get("old", True), r.get("aum") or 0))
        for r in scheme_rows:
            r["prim"] = r is primary
        table += scheme_rows
        dump(SITE / "data" / "s" / f"{pid}.json", detail)
        if mkey and mkey not in masters:
            t = todo.setdefault(mkey, [master, 0, 0.0])
            t[1] += 1
            t[2] += sum(r.get("aum") or 0 for r in scheme_rows)

    asof = dt.date.fromordinal(latest_day).isoformat() if latest_day else ""
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).strftime("%Y-%m-%d %H:%M")
    dump(SITE / "data" / "funds.json", {"asof": asof, "built": now, "factsheet": store.load("state", {}).get("factsheet", ""),
                                        "rows": table})
    dump(SITE / "data" / "masters.json", masters)
    # Master funds that still need look-through data, biggest first
    lines = ["master_key,name,feeder_schemes,feeder_aum_thb"]
    for k, (name, count, aum) in sorted(todo.items(), key=lambda kv: -kv[1][2]):
        lines.append(f'"{k}","{name.replace(chr(34), chr(39))}",{count},{aum:.0f}')
    (SITE / "data" / "masters_todo.csv").write_text("\n".join(lines), encoding="utf-8-sig")
    print(f"Built {len(table)} share classes in {len(schemes)} schemes, NAV as of {asof}; "
          f"{len(todo)} master funds without look-through data")


if __name__ == "__main__":
    build()
