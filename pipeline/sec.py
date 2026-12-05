"""Client for the SEC Thailand Open API (v2/fund). Standard library only."""
import json, os, sys, time, threading
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

BASE = os.environ.get("SEC_API_BASE", "https://api.sec.or.th") + "/v2/fund"
GAP = float(os.environ.get("SEC_GAP", "0.08"))   # seconds between calls (all threads)
_lock = threading.Lock()
_next = 0.0


class ApiError(RuntimeError):
    pass


def _wait():
    global _next
    with _lock:
        now = time.time()
        slot = max(now, _next)
        _next = slot + GAP
    time.sleep(max(0, slot - now))


def get(path, params):
    global _next
    key = os.environ.get("SEC_API_KEY", "").strip()
    if not key:
        sys.exit("ERROR: SEC_API_KEY is not set (GitHub > Settings > Secrets and variables > Actions).")
    url = f"{BASE}{path}?{urlencode(params)}"
    for attempt in range(8):
        _wait()
        try:
            req = Request(url, headers={"Ocp-Apim-Subscription-Key": key, "Accept": "application/json"})
            with urlopen(req, timeout=90) as r:
                body = r.read()
                return json.loads(body) if body.strip() else {}
        except HTTPError as e:
            if e.code in (204, 404):
                return {}
            if e.code in (401, 403):
                sys.exit(f"ERROR {e.code}: SEC rejected the request. Check the SEC_API_KEY secret.")
            if e.code == 400:
                raise ApiError(f"400 {path}: {e.read()[:300]!r}")
            delay = min(60, 2 ** attempt)
            if e.code == 429:
                delay = max(delay, 20)
                with _lock:
                    _next = max(_next, time.time() + delay)
            print(f"  HTTP {e.code} on {path}; retry in {delay}s", flush=True)
            time.sleep(delay)
        except (URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
            print(f"  {type(e).__name__} on {path}; retry", flush=True)
            time.sleep(min(60, 2 ** attempt))
    raise ApiError(f"gave up: {path}")


def get_all(path, params=None, info=None):
    """Follow next_cursor until the last page. `info`, if given, records how paging went."""
    rows, cursor, seen = [], None, set()
    while True:
        p = dict(params or {}, page_size=100)
        if cursor:
            p["next_cursor"] = cursor
        d = get(path, p)
        items = d.get("items") or []
        for _ in range(3):                 # an empty page in the middle of a listing is suspicious
            if items or not p.get("next_cursor"):
                break
            time.sleep(5)
            d = get(path, p)
            items = d.get("items") or []
        rows += items
        cursor = d.get("next_cursor")
        if info is not None:
            info["pages"] = info.get("pages", 0) + 1
            info["end"] = ("EMPTY PAGE" if not items and p.get("next_cursor") else "REPEATED CURSOR" if cursor in seen
                           else "no items" if not items else "ok" if not cursor else "")
        if not cursor or not items or cursor in seen:
            return rows
        seen.add(cursor)
