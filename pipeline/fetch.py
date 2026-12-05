"""Download everything from the SEC.

  python pipeline/fetch.py                 daily run (recent NAVs; weekly factsheet/portfolio)
  python pipeline/fetch.py --years 10      also backfill 10 years (resumable)
"""
import argparse, datetime as dt, sys, time, traceback
from concurrent.futures import ThreadPoolExecutor
from sec import get_all, ApiError
import store
from store import cls_name

BKK = dt.timezone(dt.timedelta(hours=7))
TODAY = dt.datetime.now(BKK).date()


def log(*a):
    print(*a, flush=True)


def keep_if_shrunk(name, new, old, count):
    """Never replace good data with a suspiciously small download."""
    if old and count(new) < count(old) * 0.8:
        log(f"  WARNING {name}: got {count(new)} vs {count(old)} before; keeping previous data")
        return
    if not count(new):
        log(f"  WARNING {name}: nothing returned")
        return
    store.save(name, new)
    log(f"  {name}: {count(new)}")


def profiles():
    log("Fund list")
    rows = get_all("/general-info/profiles", {"fund_status": "Registered"})
    specs = get_all("/general-info/specifications")
    old = store.load("profiles")
    keep_if_shrunk("profiles", {"rows": rows, "specs": specs}, old, lambda d: len(d["rows"]))


# ---------------------------------------------------------------- NAV
def week_windows(start, end):
    d = start - dt.timedelta(days=start.weekday())   # Mondays, so resume keys are stable
    while d <= end:
        yield d, min(d + dt.timedelta(days=6), end)
        d += dt.timedelta(days=7)


def parse_nav(rows):
    out = {}
    for r in rows:
        date, nav = (r.get("nav_date") or "")[:10], store.num(r.get("last_val"))
        if r.get("proj_id") and date and nav and nav > 0:
            aum = store.num(r.get("net_asset"))
            out[(r["proj_id"], cls_name(r.get("fund_class_name")), date)] = (repr(nav), "" if aum is None else repr(aum))
    return out


def save_navs(found):
    by_year = {}
    for k, v in found.items():
        by_year.setdefault(int(k[2][:4]), {})[k] = v
    for year, rows in by_year.items():
        current = store.load_nav_year(year)
        current.update(rows)
        store.save_nav_year(year, current)


def nav_window(win):
    a, b = win
    return a, parse_nav(get_all("/daily-info/nav", {"start_nav_date": a.isoformat(), "end_nav_date": b.isoformat()}))


def navs_by_date(windows):
    """Quick sweep: everything the API lists for each week. It can leave funds out, hence navs_by_fund."""
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(nav_window, windows))
    found = {}
    for a, rows in results:
        found.update(rows)
        log(f"  week of {a}: {len(rows)} rows, latest {max((k[2] for k in rows), default='-')}")
    save_navs(found)


def nav_fund(pid, start):
    """One fund's NAVs since `start`; None if the request failed."""
    def ask(a, b):
        return get_all("/daily-info/nav", {"proj_id": pid, "start_nav_date": a.isoformat(), "end_nav_date": b.isoformat()})
    try:
        try:
            return parse_nav(ask(start, TODAY))
        except ApiError as e:
            if not str(e).startswith("400") or (TODAY - start).days <= 366:
                raise
            rows, a = [], start              # long ranges refused: go year by year
            while a <= TODAY:
                b = min(a + dt.timedelta(days=365), TODAY)
                rows += ask(a, b)
                a = b + dt.timedelta(days=1)
            return parse_nav(rows)
    except ApiError as e:
        log(f"  {pid}: {e}")
        return None


def navs_by_fund(ids, start, deadline, years=0):
    """Ask fund by fund, saving every 250 funds. With `years`, remember which funds are finished."""
    got = empty = bad = total = 0
    first, last = "9999", ""
    for i in range(0, len(ids), 250):
        if time.time() > deadline:
            log(f"  time budget used up; {len(ids) - i} funds left. Run the backfill again to continue.")
            break
        batch = ids[i:i + 250]
        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(lambda p: nav_fund(p, start), batch))
        found, finished = {}, []
        for pid, rows in zip(batch, results):
            if rows is None:
                bad += 1
            elif not rows:
                empty += 1                   # not marked as finished, so it is asked again next time
            else:
                got += 1
                finished.append(pid)
                found.update(rows)
        save_navs(found)
        total += len(found)
        if found:
            first, last = min(first, min(k[2] for k in found)), max(last, max(k[2] for k in found))
        if years:
            state = store.load("state", {})
            done = state.get("funds_done", {})
            done.update({p: years for p in finished})
            state["funds_done"] = done
            store.save("state", state)
        log(f"  {i + len(batch)}/{len(ids)} funds: {got} with data, {empty} empty, {bad} failed; "
            f"{total} rows, {first if total else '-'} .. {last or '-'}")


def fund_ids():
    return sorted({r["proj_id"] for r in store.load("profiles", {}).get("rows", []) if r.get("proj_id")})


# ---------------------------------------------------------------- factsheet and portfolio
FACTSHEET = {"fees": "fees", "performance": "performance", "statistics": "statistics",
             "risk": "risk-spectrum", "benchmarks": "benchmarks", "alloc": "asset-allocation",
             "top5": "top5-holdings", "divpolicy": "dividend-policy", "urls": "urls"}


def latest_per_fund(rows, date_key):
    newest = {}
    for r in rows:
        k = (r.get("proj_id"), cls_name(r.get("fund_class_name")))
        newest[k] = max(newest.get(k, ""), r.get(date_key) or "")
    return [r for r in rows if (r.get(date_key) or "") == newest[(r.get("proj_id"), cls_name(r.get("fund_class_name")))]]


def bulk_or_each(path, params):
    """One bulk download; if the API insists on a proj_id, ask fund by fund."""
    try:
        rows = get_all(path, params)
        if rows:
            return rows
    except ApiError as e:
        log(f"  bulk request failed ({e}); fetching fund by fund")
    ids = sorted({r["proj_id"] for r in store.load("profiles", {}).get("rows", []) if r.get("proj_id")})
    if not ids or not get_all(path, dict(params, proj_id=ids[0])) and not get_all(path, dict(params, proj_id=ids[len(ids) // 2])):
        return []
    with ThreadPoolExecutor(8) as pool:
        return [r for part in pool.map(lambda i: get_all(path, dict(params, proj_id=i)), ids) for r in part]


def factsheets():
    log("Factsheet data")
    old = store.load("factsheet", {})
    out = dict(old)
    for key, path in FACTSHEET.items():
        try:
            if key == "urls":
                rows = latest_per_fund(bulk_or_each(f"/factsheet/{path}", {}), "as_of_date")
            else:
                rows = latest_per_fund(bulk_or_each(f"/factsheet/{path}", {"latest": "true"}), "start_date")
        except ApiError as e:
            log(f"  WARNING {key}: {e}")
            continue
        for r in rows:                       # drop long text we never show
            r.pop("fee_other_desc", None)
        funds = len({r.get("proj_id") for r in rows})
        before = len({r.get("proj_id") for r in old.get(key, [])})
        if not funds or funds < before * 0.8:
            log(f"  WARNING {key}: only {funds} funds (before {before}); keeping previous")
            continue
        out[key] = rows
        log(f"  {key}: {funds} funds")
    store.save("factsheet", out)


def dividends():
    log("Dividends")
    rows = get_all("/daily-info/dividend-history")
    keep_if_shrunk("dividends", rows, store.load("dividends"), len)


def portfolio():
    """Full holdings: keep each fund's most recent reported month."""
    log("Full portfolios")
    y, m = divmod(TODAY.year * 12 + TODAY.month - 1 - 8, 12)
    rows = get_all("/outstanding/portfolio", {"start_period": f"{y}{m + 1:02d}", "end_period": TODAY.strftime("%Y%m")})
    newest = {}
    for r in rows:
        pid, period = r.get("proj_id"), str(r.get("period") or "")   # period may be a number or text
        newest[pid] = max(newest.get(pid, ""), period)
    out = {}
    for r in rows:
        pid = r.get("proj_id")
        if pid and str(r.get("period") or "") == newest[pid]:
            p = out.setdefault(pid, {"asof": str(r.get("as_of_date") or r.get("period") or ""), "rows": []})
            p["rows"].append([r.get("assetliab_desc") or "", r.get("issue_code") or "", r.get("isin_code") or "",
                              r.get("issuer") or "", store.num(r.get("percent_nav"))])
    keep_if_shrunk("portfolio", out, store.load("portfolio"), len)


def stale(name, days):
    stamp = store.load("state", {}).get(name)
    return not stamp or (TODAY - dt.date.fromisoformat(stamp)).days >= days


def stamp(name):
    state = store.load("state", {})
    state[name] = TODAY.isoformat()
    store.save("state", state)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=21, help="recent days re-downloaded to catch late NAVs")
    ap.add_argument("--years", type=int, default=0, help="backfill this many years")
    ap.add_argument("--minutes", type=int, default=280, help="stop backfilling after this long")
    ap.add_argument("--refresh", action="store_true", help="force the weekly refresh now")
    a = ap.parse_args()
    deadline = time.time() + a.minutes * 60
    failed = []

    def step(label, fn):
        try:
            fn()
            return True
        except Exception as e:
            log(f"ERROR in {label}: {e!r}")
            traceback.print_exc()
            failed.append(label)
            return False

    step("fund list", profiles)
    log("Recent NAV")
    recent = list(week_windows(TODAY - dt.timedelta(days=a.days), TODAY))[::-1]
    step("recent NAV by date", lambda: navs_by_date(recent))
    log("Recent NAV, fund by fund")
    step("recent NAV by fund", lambda: navs_by_fund(fund_ids(), TODAY - dt.timedelta(days=a.days), deadline))
    for name, fn, every in (("dividends", dividends, 1), ("factsheet", factsheets, 7), ("portfolio", portfolio, 7)):
        if a.refresh or stale(name, every):
            if step(name, fn):
                stamp(name)
    if a.years:
        log(f"Backfill {a.years} years")
        done = store.load("state", {}).get("funds_done", {})
        todo = [p for p in fund_ids() if done.get(p, 0) < a.years]
        start = TODAY - dt.timedelta(days=round(365.25 * a.years) + 14)
        step("backfill", lambda: navs_by_fund(todo, start, deadline, a.years))
    if failed:
        sys.exit("Finished with errors in: " + ", ".join(failed))


if __name__ == "__main__":
    main()
