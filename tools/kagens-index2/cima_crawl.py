#!/usr/bin/env python3
"""KageNS index builder — CimaCloud crawler + TMDB matcher.

Crawls CimaCloud's /all catalog (which already carries name/year/type and a TMDB
poster path), matches each work to a TMDB id by typed search + year + scoring,
and emits an index:  "tmdb:<tv|mv>:<id>" -> {cima, name, year, poster, backdrop}

Full run: PAGES=0 (all). Sample: PAGES=N.  TMDB_KEY from env or default.
"""
import os, sys, json, time, re, urllib.parse, urllib.request, gzip, io

TMDB_KEY = os.environ.get("TMDB_KEY", "c6b6599c1d9420b75e1843d2af15cf1b")
CONFIG_URL = "https://cloud-day.online/v1.3/CloudDay/uploads/config_v1.3.json"
UA = "okhttp/4.10.0"
PAGES = int(os.environ.get("PAGES", "0"))          # 0 = all
SLEEP = float(os.environ.get("SLEEP", "0.05"))     # between TMDB calls


def http(url, data=None, headers=None, timeout=25):
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def cima_base():
    d = json.loads(http(CONFIG_URL))
    return d["data"][0]["cloudday"].rstrip("/")


def cima_page(base, type_, page):
    body = urllib.parse.urlencode({"type": type_, "sort": "1", "page": page}).encode()
    txt = http(f"{base}/v1.3/api/all", data=body,
               headers={"Content-Type": "application/x-www-form-urlencoded"})
    d = json.loads(txt)
    return d.get("results", []), int(d.get("total_pages", 1))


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
            txt = http(f"https://api.themoviedb.org/3/search/{kind}?api_key={TMDB_KEY}&language=ar&query={enc}{y}")
            return json.loads(txt).get("results", [])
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
    res = (best["id"], bestscore) if (best and bestscore >= 40) else (None, bestscore)
    _tmdb_cache[key] = res
    return res


def main():
    base = cima_base()
    print(f"cima base = {base}", file=sys.stderr)
    index = {}
    stats = {"items": 0, "matched": 0}
    for type_, series in ((1, False), (2, True)):
        _, total = cima_page(base, type_, 1)
        last = total if PAGES == 0 else min(PAGES, total)
        print(f"type={type_} pages={last}/{total}", file=sys.stderr)
        for p in range(1, last + 1):
            try:
                items, _ = cima_page(base, type_, p)
            except Exception as e:
                print(f"  page {p} failed: {e}", file=sys.stderr)
                continue
            for it in items:
                stats["items"] += 1
                name = (it.get("name") or "").strip()
                year = it.get("year")
                year = int(year) if str(year).isdigit() else None
                if not name:
                    continue
                tid, sc = tmdb_match(name, year, series)
                if tid:
                    k = f"tmdb:{'tv' if series else 'mv'}:{tid}"
                    e = index.setdefault(k, {"name": name, "year": year, "s": {}})
                    e["s"]["cima"] = f"{it.get('type')}/{it.get('id')}"
                    if it.get("poster"):
                        e.setdefault("poster", it["poster"])
                    if it.get("backdrop"):
                        e.setdefault("backdrop", it["backdrop"])
                    stats["matched"] += 1
            if p % 10 == 0:
                print(f"  ...type {type_} page {p}  matched={stats['matched']}", file=sys.stderr)
    out = os.environ.get("OUT", "/home/claude/shado-sources/kage/kagens-index.json")
    json.dump(index, open(out, "w", encoding="utf-8"), ensure_ascii=False)
    raw = json.dumps(index, ensure_ascii=False).encode()
    gz = gzip.compress(raw)
    open(out + ".gz", "wb").write(gz)
    print(json.dumps({**stats, "unique_works": len(index),
                      "raw_kb": len(raw)//1024, "gz_kb": len(gz)//1024}, ensure_ascii=False))


if __name__ == "__main__":
    main()
