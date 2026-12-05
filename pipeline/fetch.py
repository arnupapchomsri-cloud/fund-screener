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


PAGING = {}    # week or day -> how the download went


def nav_window(win):
    a, b = win
    info = PAGING[win] = {}
    rows = get_all("/daily-info/nav", {"start_nav_date": a.isoformat(), "end_nav_date": b.isoformat()}, info)
    info["raw"] = len(rows)
    out = {}
    for r in rows:
        date, nav = (r.get("nav_date") or "")[:10], store.num(r.get("last_val"))
        if r.get("proj_id") and date and nav and nav > 0:
            aum = store.num(r.get("net_asset"))
            out[(r["proj_id"], cls_name(r.get("fund_class_name")), date)] = (repr(nav), "" if aum is None else repr(aum))
    return a, out


def navs(windows, deadline, mark_done):
    """Fetch in batches, newest first, writing to disk after each batch."""
    state = store.load("state", {})
    done = set(state.get("weeks", []))
    for i in range(0, len(windows), 8):
        if time.time() > deadline:
            log(f"  time budget used up; {len(windows) - i} weeks left. Run the backfill again to continue.")
            return False
        batch = windows[i:i + 8]
        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(nav_window, batch))
        by_year = {}
        for _, rows in results:
            for k, v in rows.items():
                by_year.setdefault(int(k[2][:4]), {})[k] = v
        for year, rows in by_year.items():
            current = store.load_nav_year(year)
            current.update(rows)
            store.save_nav_year(year, current)
        if mark_done:
            # only weeks old enough that late submissions have arrived
            done |= {a.isoformat() for a, _ in batch if (TODAY - a).days > 30}
            state["weeks"] = sorted(done)
            store.save("state", state)
        log(f"  {batch[-1][0]} .. {batch[0][1]}: {sum(len(r) for _, r in results)} rows")
        if not mark_done:
            for (a, rows), win in zip(results, batch):
                i_ = PAGING[win]
                log(f"    week of {a}: {len(rows)} rows (raw {i_['raw']}, pages {i_.get('pages')}, end {i_.get('end')}), "
                    f"latest NAV date {max((k[2] for k in rows), default='-')}")
    return True


def check_nav():
    """Ask for single days and compare with what is stored, to catch incomplete downloads."""
    log("NAV completeness check")
    monday = TODAY - dt.timedelta(days=TODAY.weekday())
    for weeks in (1, 2, 3):
        day = monday - dt.timedelta(weeks=weeks) + dt.timedelta(days=2)    # a Wednesday
        _, fresh = nav_window((day, day))
        stored = {k for k in store.load_nav_year(day.year) if k[2] == day.isoformat()}
        i = PAGING[(day, day)]
        log(f"  {day}: single-day query {len(fresh)} rows (raw {i['raw']}, pages {i.get('pages')}, end {i.get('end')}); "
            f"stored {len(stored)}; new in this query {len(set(fresh) - stored)}; missing from it {len(stored - set(fresh))}")


def probe_funds():
    """Ask fund by fund for rows that the by-date query leaves out."""
    log("NAV per-fund probe")
    monday = TODAY - dt.timedelta(days=TODAY.weekday())
    day = monday - dt.timedelta(weeks=1) + dt.timedelta(days=2)
    _, fresh = nav_window((day, day))
    stored = {k for k in store.load_nav_year(day.year) if k[2] == day.isoformat()}
    gone = sorted(stored - set(fresh))
    shown = {k[0] for k in fresh}
    log(f"  {day}: {len(gone)} rows missing, from {len({k[0] for k in gone})} funds; "
        f"{len({k[0] for k in gone} - shown)} of those funds are absent altogether")
    listed = sorted({r["proj_id"] for r in store.load("profiles", {}).get("rows", []) if r.get("proj_id")})
    never = [p for p in listed if p not in {k[0] for k in stored}]
    log(f"  funds listed: {len(listed)}; with no stored NAV that day: {len(never)}")
    step_ = max(1, len(gone) // 5)
    sample = [(k[0], "was stored before") for k in gone[::step_][:5]]
    sample += [(p, "never seen") for p in never[::max(1, len(never) // 5)][:5]]
    for pid, kind in sample:
        info = {}
        rows = get_all("/daily-info/nav", {"proj_id": pid, "start_nav_date": (day - dt.timedelta(days=2)).isoformat(),
                                           "end_nav_date": TODAY.isoformat()}, info)
        dates = sorted({(r.get("nav_date") or "")[:10] for r in rows})
        classes = {cls_name(r.get("fund_class_name")) for r in rows}
        log(f"  {pid} ({kind}): {len(rows)} rows, {len(classes)} classes, dates {dates[0] if dates else '-'} .. "
            f"{dates[-1] if dates else '-'}, has {day}: {day.isoformat() in dates}")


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
    step("recent NAV", lambda: navs(recent, deadline, False))
    step("NAV check", check_nav)
    step("NAV probe", probe_funds)
    for name, fn, every in (("dividends", dividends, 1), ("factsheet", factsheets, 7), ("portfolio", portfolio, 7)):
        if a.refresh or stale(name, every):
            if step(name, fn):
                stamp(name)
    if a.years:
        log(f"Backfill {a.years} years")
        done = set(store.load("state", {}).get("weeks", []))
        start = TODAY - dt.timedelta(days=round(365.25 * a.years) + 14)
        todo = [w for w in week_windows(start, TODAY) if w[0].isoformat() not in done and (TODAY - w[0]).days > a.days]
        step("backfill", lambda: navs(todo[::-1], deadline, True))
    if failed:
        sys.exit("Finished with errors in: " + ", ".join(failed))


if __name__ == "__main__":
    main()
