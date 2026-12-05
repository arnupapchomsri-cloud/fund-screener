"""Raw data files kept between runs (published as GitHub Release assets, not committed)."""
import csv, gzip, io, json, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STORE = Path(os.environ.get("DATA_DIR", ROOT / "store"))


def cls_name(v):
    v = (v or "").strip()
    return "main" if v in ("", "-") else v


def num(v):
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def _atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def load(name, default=None):
    p = STORE / f"{name}.json.gz"
    if not p.exists():
        return default
    return json.loads(gzip.decompress(p.read_bytes()))


def save(name, obj):
    data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
    _atomic(STORE / f"{name}.json.gz", gzip.compress(data, mtime=0))


def load_nav_year(year):
    """{(proj_id, class, date): (nav, net_asset)}"""
    p = STORE / f"nav-{year}.csv.gz"
    out = {}
    if p.exists():
        with gzip.open(p, "rt", encoding="utf-8", newline="") as f:
            for pid, cls, date, nav, aum in csv.reader(f):
                out[(pid, cls, date)] = (nav, aum)
    return out


def save_nav_year(year, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    for k in sorted(rows):
        w.writerow([*k, *rows[k]])
    _atomic(STORE / f"nav-{year}.csv.gz", gzip.compress(buf.getvalue().encode(), mtime=0))


def nav_years():
    return sorted(int(p.name[4:8]) for p in STORE.glob("nav-*.csv.gz"))
