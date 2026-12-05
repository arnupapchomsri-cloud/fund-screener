"""Returns and risk computed from daily NAV, with dividends reinvested."""
import bisect, datetime as dt, math


def total_return_index(days, navs, dividends):
    """days: sorted ordinals. dividends: {book_close_ordinal: baht per unit}.
    A payout is added back on the first NAV date on or after book close."""
    if not dividends:
        return list(navs)
    add = {}
    for d, amount in dividends.items():
        i = bisect.bisect_left(days, d)
        if 0 < i < len(days) and days[i] - d <= 10:
            add[i] = add.get(i, 0) + amount
    out = [navs[0]]
    for i in range(1, len(navs)):
        out.append(out[-1] * (navs[i] + add.get(i, 0)) / navs[i - 1])
    return out


def months_back(day, months):
    d = dt.date.fromordinal(day)
    y, m = divmod(d.year * 12 + d.month - 1 - months, 12)
    last = (dt.date(y + (m == 11), (m + 1) % 12 + 1, 1) - dt.timedelta(days=1)).day
    month_end = (d + dt.timedelta(days=1)).month != d.month
    return dt.date(y, m + 1, last if month_end else min(d.day, last)).toordinal()


def value_at(days, idx, target, slack=10):
    """Value on or before target; None when history does not reach it."""
    i = bisect.bisect_right(days, target) - 1
    if i < 0 or target - days[i] > slack:
        return None
    return idx[i]


def compute(days, idx):
    end, now = days[-1], idx[-1]
    out = {}

    def put(key, base, years=1.0):
        if base:
            r = now / base
            if years > 1:
                r = r ** (1 / years)
            out[key] = round((r - 1) * 100, 2)

    if len(days) > 1 and end - days[-2] <= 10:
        put("d1", idx[-2])
    put("w1", value_at(days, idx, end - 7))
    for key, m, y in (("m1", 1, 1), ("m3", 3, 1), ("m6", 6, 1), ("y1", 12, 1), ("y3", 36, 3), ("y5", 60, 5), ("y10", 120, 10)):
        put(key, value_at(days, idx, months_back(end, m)), y)
    year = dt.date.fromordinal(end).year
    put("ytd", value_at(days, idx, dt.date(year - 1, 12, 31).toordinal()))
    cal = {}
    for y in range(max(dt.date.fromordinal(days[0]).year + 1, year - 10), year):
        a = value_at(days, idx, dt.date(y - 1, 12, 31).toordinal())
        b = value_at(days, idx, dt.date(y, 12, 31).toordinal())
        if a and b:
            cal[str(y)] = round((b / a - 1) * 100, 2)
    out["cal"] = cal
    for key, span in (("1", 12), ("3", 36)):
        start = months_back(end, span)
        if days[0] > start + 10:
            continue
        i = bisect.bisect_left(days, start)
        window = idx[i:]
        rets = [math.log(window[j] / window[j - 1]) for j in range(1, len(window))]
        if len(rets) < 40 * int(key):
            continue
        mean = sum(rets) / len(rets)
        per_year = len(rets) / int(key)
        out["vol" + key] = round(math.sqrt(sum((r - mean) ** 2 for r in rets) / (len(rets) - 1) * per_year) * 100, 2)
        peak, worst = window[0], 0.0
        for v in window:
            peak = max(peak, v)
            worst = min(worst, v / peak - 1)
        out["mdd" + key] = round(worst * 100, 2)
    return out
