"""Compare our NAV-based 1-year return with the AMC-published one, on the AMC's own end date.

Runs inside the workflow after build.py (reads site/data). Writes site_check/returns_check.csv
and prints a summary. A big gap on the SAME end date points to a bug (dividends, unit split, NAV jump).
"""
import csv, datetime as dt, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import metrics  # noqa: E402
import store  # noqa: E402

DATA = Path("site/data")
OUT = Path("site_check")
THRESH = 2.0  # percentage points


def one_year(label):
    s = re.sub(r"\s+", "", str(label)).lower()
    return bool(re.fullmatch(r"(1ปี|12เดือน|1year|1y|1yr|1ปีย้อนหลัง)", s))


def parse_day(x):
    try:
        return dt.date.fromisoformat(str(x)[:10])
    except ValueError:
        return None


def main():
    rows = json.loads((DATA / "funds.json").read_text(encoding="utf-8"))["rows"]
    labels, out, skipped = {}, [], {"no_hist": 0, "no_official": 0, "bad_date": 0, "too_short": 0}
    cache, cov, keep = {}, [], {}
    for r in rows:
        hp = DATA / "h" / f"{r['k']}.json"
        if not hp.exists():
            skipped["no_hist"] += 1
            cov.append({"code": r["code"], "k": r["k"], "pid": r["pid"], "cls": r["cls"], "name": r["n"], "amc": r["amc"],
                        "points": 0, "first": "", "last": "", "max_gap_days": "", "nav_in_table": r.get("nav", "")})
            continue
        hh = json.loads(hp.read_text(encoding="utf-8"))
        dd = [hh["d0"]]
        for g in hh["d"]:
            dd.append(dd[-1] + g)
        cov.append({"code": r["code"], "k": r["k"], "pid": r["pid"], "cls": r["cls"], "name": r["n"], "amc": r["amc"],
                    "points": len(dd), "first": dt.date.fromordinal(dd[0]).isoformat(), "last": dt.date.fromordinal(dd[-1]).isoformat(),
                    "max_gap_days": max(hh["d"]) if hh["d"] else 0, "nav_in_table": r.get("nav", "")})
        sp = DATA / "s" / f"{r['pid']}.json"
        if r["pid"] not in cache:
            cache[r["pid"]] = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
        cd = cache[r["pid"]].get("classes", {}).get(r["cls"], {})
        fund = (cd.get("official") or {}).get("fund") or {}
        for lab in fund:
            labels[lab] = labels.get(lab, 0) + 1
        off = next((v for k, v in fund.items() if one_year(k)), None)
        if off is None:
            skipped["no_official"] += 1
            continue
        end = parse_day(cd.get("perfAsof"))
        if not end:
            skipped["bad_date"] += 1
            continue
        h = json.loads(hp.read_text(encoding="utf-8"))
        days = [h["d0"]]
        for d in h["d"]:
            days.append(days[-1] + d)
        idx = h.get("tri") or h["nav"]
        e = end.toordinal()
        a = metrics.value_at(days, idx, e)
        b = metrics.value_at(days, idx, metrics.months_back(e, 12))
        if not a or not b or days[0] > metrics.months_back(e, 12):
            skipped["too_short"] += 1
            continue
        mine = round((a / b - 1) * 100, 2)
        if abs(mine - off) > 10:
            keep[r["code"]] = (days, h["nav"], idx, e)
        out.append({"code": r["code"], "pid": r["pid"], "cls": r["cls"], "name": r["n"], "amc": r["amc"], "end": end.isoformat(),
                    "official_1y": off, "ours_1y": mine, "gap": round(mine - off, 2), "div": r["div"],
                    "jump": r.get("jump"), "nodiv": r.get("nodiv")})
    out.sort(key=lambda x: -abs(x["gap"]))
    OUT.mkdir(exist_ok=True)
    # NAV around both ends of the 1-year window and the biggest one-day moves, for classes that differ by more than 10 points
    win = []
    for code, (days, nav, idx, e) in keep.items():
        b = metrics.months_back(e, 12)
        for tag, centre in (("end", e), ("start", b)):
            for i, d in enumerate(days):
                if abs(d - centre) <= 7:
                    win.append({"code": code, "window": tag, "date": dt.date.fromordinal(d).isoformat(), "nav": nav[i], "index": round(idx[i], 4)})
        moves = sorted(((abs(nav[i] / nav[i - 1] - 1), i) for i in range(1, len(nav)) if days[i] >= b - 30), reverse=True)[:3]
        for m, i in moves:
            win.append({"code": code, "window": "big_move", "date": dt.date.fromordinal(days[i]).isoformat(),
                        "nav": f"{nav[i - 1]} -> {nav[i]}", "index": round(m * 100, 2)})
    with open(OUT / "nav_window.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["code", "window", "date", "nav", "index"])
        w.writeheader()
        w.writerows(win)
    with open(OUT / "returns_check.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]) if out else ["empty"])
        w.writeheader()
        w.writerows(out)
    cov.sort(key=lambda x: (x["points"], x["code"]))
    with open(OUT / "nav_coverage.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(cov[0]) if cov else ["empty"])
        w.writeheader()
        w.writerows(cov)
    short = [c for c in cov if 0 < c["points"] < 250]
    print(f"NAV history: none={skipped['no_hist']}, under 250 points={len(short)}, total rows={len(cov)}")
    (OUT / "period_labels.json").write_text(json.dumps(labels, ensure_ascii=False, indent=1), encoding="utf-8")
    # why do dividend-paying classes have no payouts? compare class names in the dividend feed with ours
    try:
        dv = store.load("dividends", []) or []
    except Exception as e:  # diagnostic only
        dv, _ = [], print("dividends not loadable:", e)
    by_pid = {}
    for d in dv:
        by_pid.setdefault(d.get("proj_id"), []).append(d)
    dbg = []
    for r in rows:
        if r.get("div") == "Dividend" and r.get("nodiv"):
            ds = by_pid.get(r["pid"], [])
            dbg.append({"code": r["code"], "pid": r["pid"], "cls": r["cls"], "rows_for_pid": len(ds),
                        "class_names_in_feed": "|".join(sorted({str(d.get("class_abbr_name")) for d in ds}))[:80],
                        "latest_book_close": max((str(d.get("book_close_date"))[:10] for d in ds), default=""),
                        "feed_total": len(dv)})
    with open(OUT / "dividend_debug.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(dbg[0]) if dbg else ["empty"])
        w.writeheader()
        w.writerows(dbg)
    print(f"dividend feed rows: {len(dv)}; dividend classes without payouts: {len(dbg)}; "
          f"with feed rows for the same fund: {sum(1 for x in dbg if x['rows_for_pid'])}")
    bad = [x for x in out if abs(x["gap"]) > THRESH]
    print(f"compared {len(out)} classes; gap > {THRESH} pts: {len(bad)}; skipped: {skipped}")
    print("period labels seen:", dict(sorted(labels.items(), key=lambda x: -x[1])[:12]))
    for x in out[:15]:
        print(x["code"], x["end"], x["official_1y"], x["ours_1y"], x["gap"])


if __name__ == "__main__":
    main()
