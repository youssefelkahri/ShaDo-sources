#!/usr/bin/env python3
"""يربط أعمال MovieBox (واجهة الويب العامة) بـ TMDB ويكتب kage/link/moviebox.json.
الأعمال المربوطة سابقًا تُحفظ ولا يُعاد البحث عنها. المفتاح: متغير TMDB_KEY."""
import json, os, re, sys, time, urllib.parse, urllib.request

KEY = os.environ["TMDB_KEY"]
OUT = "kage/link/moviebox.json"
API = "https://h5-api.aoneroom.com/wefeed-h5api-bff"
UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/140.0.0.0 Mobile Safari/537.36"
HDR = {"User-Agent": UA, "Referer": "https://officialmoviebox.com/", "Origin": "https://officialmoviebox.com", "Accept": "application/json"}
ADULT = re.compile(r"(?i)\b(erotic|hot|adult|18\+|hentai|ecchi|porn)\b")
HIDDEN = re.compile(r"(?i)boy'?s'?\s*love|\bBL\b|yaoi|adult")


def get(url, retries=3):
    for i in range(retries):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=HDR), timeout=25))
        except Exception:
            time.sleep(1.5 * (i + 1))
    return None


def tm(path, **q):
    q["api_key"] = KEY
    return get("https://api.themoviedb.org/3/" + path + "?" + urllib.parse.urlencode(q))


def norm(t): return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()
def clean(t): return re.sub(r"\s*\[[^\]]*\]\s*$", "", t).strip()
def base_of(t): return re.sub(r"\s*[\(:–-].*$", "", t)


def search(kind, title, yr):
    res = []
    for q in (title, base_of(title)):
        r = tm("search/" + kind, query=q)
        res = (r or {}).get("results", [])
        if res: break
    n, b = norm(title), norm(base_of(title))
    best, bs = None, -99
    for r in res[:10]:
        t = r.get("name") or r.get("title") or ""
        o = r.get("original_name") or r.get("original_title") or ""
        y = (r.get("first_air_date") or r.get("release_date") or "")[:4]
        if norm(t) == n or norm(o) == n: sc = 10
        elif norm(t) == b or norm(o) == b: sc = 6
        else: continue
        if yr and y:
            d = int(y) - int(yr)
            sc += 3 if d == 0 else 2 if abs(d) == 1 else (1 if kind == "tv" and d < 0 else -4)
        sc += min(r.get("popularity", 0) / 100, 2)
        if sc > bs: bs, best = sc, r
    return best, bs


def main():
    old = {}
    if os.path.exists(OUT):
        old = {o["srcId"]: o for o in json.load(open(OUT, encoding="utf-8")).get("items", [])}
    res = urllib.request.urlopen(urllib.request.Request(API + "/home?host=officialmoviebox.com", headers=HDR), timeout=30)
    data = json.load(res)["data"]
    items, seen = [], set()
    for s in data["operatingList"]:
        if HIDDEN.search(s.get("title") or ""): continue
        for x in s.get("subjects") or []:
            if x["subjectId"] in seen or x.get("isPornographic") or ADULT.search(x.get("genre", "")): continue
            seen.add(x["subjectId"]); items.append(x)
    if len(items) < 50:
        sys.exit("home returned too few items; keeping old file")
    out, new = [], 0
    for x in items:
        sid = x["subjectId"]
        if sid in old and "poster" in old[sid] and (old[sid].get("tmdbId") or old[sid].get("tried", 0) >= 3):
            out.append(old[sid]); continue
        tv = x["subjectType"] == "2"
        title, yr = clean(x["title"]), (x.get("releaseDate") or "")[:4]
        kind = "tv" if tv else "movie"
        m, sc = search(kind, title, yr)
        if not m or sc < 7:
            m2, sc2 = search("movie" if tv else "tv", title, yr)
            if m2 and sc2 > sc: m, sc, kind = m2, sc2, ("movie" if tv else "tv")
        if m and sc < 7: m = None
        new += 1
        out.append({"srcId": sid, "srcUrl": f"https://officialmoviebox.com/detail/{x['detailPath']}?id={sid}",
                    "title": title, "year": yr, "type": kind, "tmdbId": m["id"] if m else None,
                    "poster": (m or {}).get("poster_path"), "rating": round((m or {}).get("vote_average") or 0, 1), "tried": 0 if m else old.get(sid, {}).get("tried", 0) + 1})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    linked = sum(1 for o in out if o["tmdbId"])
    json.dump({"source": "MovieBox", "total": len(out), "linked": linked, "items": out},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"total={len(out)} linked={linked} new={new}")


main()
