"""Compare our NAV-based 1-year return with the AMC-published one, on the AMC's own end date.

Runs inside the workflow after build.py (reads site/data). Writes site_check/returns_check.csv
and prints a summary. A big gap on the SAME end date points to a bug (dividends, unit split, NAV jump).
"""
import csv, datetime as dt, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import metrics  # noqa: E402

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
    cache = {}
    for r in rows:
        hp = DATA / "h" / f"{r['k']}.json"
        if not hp.exists():
            skipped["no_hist"] += 1
            continue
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
        out.append({"code": r["code"], "pid": r["pid"], "cls": r["cls"], "name": r["n"], "amc": r["amc"], "end": end.isoformat(),
                    "official_1y": off, "ours_1y": mine, "gap": round(mine - off, 2), "div": r["div"],
                    "jump": r.get("jump"), "nodiv": r.get("nodiv")})
    out.sort(key=lambda x: -abs(x["gap"]))
    OUT.mkdir(exist_ok=True)
    with open(OUT / "returns_check.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]) if out else ["empty"])
        w.writeheader()
        w.writerows(out)
    (OUT / "period_labels.json").write_text(json.dumps(labels, ensure_ascii=False, indent=1), encoding="utf-8")
    bad = [x for x in out if abs(x["gap"]) > THRESH]
    print(f"compared {len(out)} classes; gap > {THRESH} pts: {len(bad)}; skipped: {skipped}")
    print("period labels seen:", dict(sorted(labels.items(), key=lambda x: -x[1])[:12]))
    for x in out[:15]:
        print(x["code"], x["end"], x["official_1y"], x["ours_1y"], x["gap"])


if __name__ == "__main__":
    main()
