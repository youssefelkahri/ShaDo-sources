#!/usr/bin/env python3
"""KageNS index builder — CimaCloud + CinemaBox crawler + TMDB matcher.

Both catalogs are fully enumerable and carry a release year, so TMDB matching
(typed search + year + scoring) is accurate. EgyWatch is NOT indexed here — it
keeps a release year in its own search and matches TMDB live inside the plugin.

Output:  "tmdb:<tv|mv>:<id>" -> {"name","year","s":{"cima":"type/id","cbox":"<id>"},"poster","backdrop"}
Also writes a gzipped copy (what the app downloads).

Full run: PAGES=0 (all). Sample: PAGES=N per category.
"""
import os, sys, json, time, re, urllib.parse, urllib.request, gzip

TMDB_KEY = os.environ.get("TMDB_KEY") or "c6b6599c1d9420b75e1843d2af15cf1b"
UA_CIMA = "okhttp/4.10.0"
UA_CBOX = "Dalvik/2.1.0 (Linux; U; Android 14; 23043RP34G Build/UKQ1.240624.001)"
CIMA_CONFIG = "https://cloud-day.online/v1.3/CloudDay/uploads/config_v1.3.json"
CBOX_BASE = "https://pucinema.albox.co/api/v4"
PAGES = int(os.environ.get("PAGES", "0"))
SLEEP = float(os.environ.get("SLEEP", "0.04"))


def http(url, data=None, headers=None, timeout=25):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def norm(s):
    s = (s or "").lower()
    s = re.sub(r"[ً-ْٰ]", "", s)
    for a, b in [("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه")]:
        s = s.replace(a, b)
    s = re.sub(r"\b(19|20)\d{2}\b", " ", s)
    s = re.sub(r"[^\w؀-ۿ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


_tmdb_cache = {}

def tmdb_match(name, year, series):
    q = re.sub(r"\b(19|20)\d{2}\b", " ", name).strip()
    key = (norm(q), year or 0, series)
    if key in _tmdb_cache:
        return _tmdb_cache[key]
    kind = "tv" if series else "movie"
    yp = "first_air_date_year" if series else "primary_release_year"
    enc = urllib.parse.quote(q)

    def fetch(with_year):
        y = f"&{yp}={year}" if (with_year and year) else ""
        try:
            return json.loads(http(f"https://api.themoviedb.org/3/search/{kind}?api_key={TMDB_KEY}&language=ar&query={enc}{y}")).get("results", [])
        except Exception:
            return []

    cands = fetch(True) or (fetch(False) if year else [])
    time.sleep(SLEEP)
    nq = norm(q)
    best, bestscore = None, -1
    for o in cands[:8]:
        t = norm(o.get("name" if series else "title", ""))
        ot = norm(o.get("original_name" if series else "original_title", ""))
        s = 0
        if nq in (t, ot):
            s += 50
        elif nq and (nq in t or t in nq or nq in ot):
            s += 30
        yy = (o.get("first_air_date" if series else "release_date") or "")[:4]
        yy = int(yy) if yy.isdigit() else None
        if yy and year:
            s += 40 if yy == year else (20 if abs(yy - year) <= 1 else 0)
        if o.get("vote_count", 0) > 10:
            s += 15
        if s > bestscore:
            best, bestscore = o, s
    res = best["id"] if (best and bestscore >= 40) else None
    _tmdb_cache[key] = res
    return res


def add(index, tid, series, tag, url, name, year, poster=None, backdrop=None):
    k = f"tmdb:{'tv' if series else 'mv'}:{tid}"
    e = index.setdefault(k, {"name": name, "year": year, "s": {}})
    e["s"][tag] = url
    if poster:
        e.setdefault("poster", poster)
    if backdrop:
        e.setdefault("backdrop", backdrop)


# ---------- CimaCloud ----------
def crawl_cima(index, stats):
    base = json.loads(http(CIMA_CONFIG, headers={"User-Agent": UA_CIMA}))["data"][0]["cloudday"].rstrip("/")
    print(f"cima base = {base}", file=sys.stderr)
    for type_, series in ((1, False), (2, True)):
        body = urllib.parse.urlencode({"type": type_, "sort": "1", "page": 1}).encode()
        first = json.loads(http(f"{base}/v1.3/api/all", data=body, headers={"User-Agent": UA_CIMA, "Content-Type": "application/x-www-form-urlencoded"}))
        total = int(first.get("total_pages", 1))
        last = total if PAGES == 0 else min(PAGES, total)
        print(f"cima type={type_} pages={last}/{total}", file=sys.stderr)
        for p in range(1, last + 1):
            try:
                body = urllib.parse.urlencode({"type": type_, "sort": "1", "page": p}).encode()
                items = json.loads(http(f"{base}/v1.3/api/all", data=body, headers={"User-Agent": UA_CIMA, "Content-Type": "application/x-www-form-urlencoded"})).get("results", [])
            except Exception as e:
                print(f"  cima page {p} fail: {e}", file=sys.stderr); continue
            for it in items:
                stats["cima_items"] += 1
                name = (it.get("name") or "").strip()
                year = it.get("year"); year = int(year) if str(year).isdigit() else None
                if not name:
                    continue
                tid = tmdb_match(name, year, series)
                if tid:
                    add(index, tid, series, "cima", f"{it.get('type')}/{it.get('id')}", name, year, it.get("poster"), it.get("backdrop"))
                    stats["cima_matched"] += 1
            if p % 20 == 0:
                print(f"  cima type {type_} page {p} matched={stats['cima_matched']}", file=sys.stderr)


# ---------- CinemaBox ----------
CBOX_CATS = [(18, False), (20, True), (8, True), (9, True), (39, True)]  # movies, series, anime, programs, cartoon

def crawl_cbox(index, stats):
    H = {"User-Agent": UA_CBOX, "App-Version": "4.6.12", "Device-Id": "0123456789abcdef", "Accept-Language": "ar"}
    for cat, series in CBOX_CATS:
        try:
            first = json.loads(http(f"{CBOX_BASE}/search?page_size=25&page_number=1&term=&category_id={cat}", headers=H))
        except Exception as e:
            print(f"  cbox cat {cat} fail: {e}", file=sys.stderr); continue
        total = int(first.get("pagination", {}).get("total_pages", 1))
        last = total if PAGES == 0 else min(PAGES, total)
        print(f"cbox cat={cat} pages={last}/{total}", file=sys.stderr)
        for p in range(1, last + 1):
            try:
                items = json.loads(http(f"{CBOX_BASE}/search?page_size=25&page_number={p}&term=&category_id={cat}", headers=H)).get("results", [])
            except Exception as e:
                print(f"  cbox cat {cat} page {p} fail: {e}", file=sys.stderr); continue
            for it in items:
                stats["cbox_items"] += 1
                name = (it.get("title") or "").strip()
                year = it.get("year"); year = int(year) if str(year).isdigit() else None
                is_series = str(it.get("type", "")).upper() != "MOVIE"
                if not name:
                    continue
                tid = tmdb_match(name, year, is_series)
                if tid:
                    add(index, tid, is_series, "cbox", str(it.get("id")), name, year, (it.get("style") or {}).get("image"))
                    stats["cbox_matched"] += 1
            if p % 20 == 0:
                print(f"  cbox cat {cat} page {p} matched={stats['cbox_matched']}", file=sys.stderr)


def main():
    index = {}
    stats = dict(cima_items=0, cima_matched=0, cbox_items=0, cbox_matched=0)
    which = os.environ.get("ONLY", "cima,cbox").split(",")
    if "cima" in which:
        crawl_cima(index, stats)
    if "cbox" in which:
        crawl_cbox(index, stats)
    out = os.environ.get("OUT", "/home/claude/shado-sources/kage/kagens-index.json")
    raw = json.dumps(index, ensure_ascii=False).encode()
    open(out, "wb").write(raw)
    open(out + ".gz", "wb").write(gzip.compress(raw, 9))
    both = sum(1 for v in index.values() if len(v["s"]) > 1)
    print(json.dumps({**stats, "unique_works": len(index), "in_both_sources": both,
                      "raw_kb": len(raw)//1024, "gz_kb": len(gzip.compress(raw, 9))//1024}, ensure_ascii=False))


if __name__ == "__main__":
    main()
