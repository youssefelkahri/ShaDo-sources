# -*- coding: utf-8 -*-
# Builds kage/kagens-index.json: a persistent name->TMDB match cache read by KageNS before live search.
# Keys come from each title's Arabic, English, original and alternative names so any source name hits.
import json, sys, time, urllib.parse, urllib.request, os
sys.path.insert(0, os.path.dirname(__file__))
import norm

KEY = os.environ.get("TMDB_KEY", "c6b6599c1d9420b75e1843d2af15cf1b")
IMG = "https://image.tmdb.org/t/p/w500"

def get(url):
    for _ in range(3):
        try:
            with urllib.request.urlopen(url, timeout=15) as r:
                return json.load(r)
        except Exception:
            time.sleep(1)
    return None

def search(q, year, series):
    kind = "tv" if series else "movie"
    yp = ("first_air_date_year" if series else "primary_release_year")
    enc = urllib.parse.quote(q)
    for extra in ([f"&{yp}={year}"] if year else []) + [""]:
        d = get(f"https://api.themoviedb.org/3/search/{kind}?api_key={KEY}&language=ar&query={enc}{extra}")
        res = (d or {}).get("results") or []
        if res:
            return res
    return []

def details(tmdb, series):
    kind = "tv" if series else "movie"
    ar = get(f"https://api.themoviedb.org/3/{kind}/{tmdb}?api_key={KEY}&language=ar&append_to_response=alternative_titles") or {}
    en = get(f"https://api.themoviedb.org/3/{kind}/{tmdb}?api_key={KEY}&language=en") or {}
    return ar, en

def names(ar, en, series):
    out = set()
    for o in (ar, en):
        for k in (("name","original_name") if series else ("title","original_title")):
            v = o.get(k)
            if v: out.add(v)
    alt = (ar.get("alternative_titles") or {})
    for item in (alt.get("titles") or alt.get("results") or []):
        t = item.get("title")
        if t: out.add(t)
    return {n for n in out if n and n.strip()}

def build(seeds):
    index = {}
    for s in seeds:
        q, year, kind, anime = s["q"], s.get("year"), s["type"], s.get("anime", False)
        series = kind == "tv"
        res = search(q, year, series)
        if not res:
            print("  MISS", q); continue
        # pick by year if given
        best = None
        for o in res:
            y = (o.get("first_air_date") or o.get("release_date") or "")[:4]
            if year and y == str(year): best = o; break
        best = best or res[0]
        tmdb = best["id"]
        ar, en = details(tmdb, series)
        entry = {
            "tmdb": tmdb, "tv": series, "anim": anime,
            "poster": (IMG + ar["poster_path"]) if ar.get("poster_path") else "",
            "backdrop": (IMG + ar["backdrop_path"]) if ar.get("backdrop_path") else "",
            "plot": ar.get("overview") or en.get("overview") or "",
        }
        ks = set()
        for nm in names(ar, en, series) | {q}:
            ks.add(norm.key(nm, series, anime))
        for k in ks:
            if k and not k.startswith("|"):
                index[k] = entry
        print(f"  OK {q} -> {tmdb} ({len(ks)} keys)")
        time.sleep(0.2)
    return index

if __name__ == "__main__":
    seeds = json.load(open(os.path.join(os.path.dirname(__file__), "seeds.json"), encoding="utf-8"))
    idx = build(seeds)
    out = os.path.join(os.path.dirname(__file__), "..", "..", "kage", "kagens-index.json")
    json.dump(idx, open(out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    print(f"wrote {len(idx)} keys -> {out}")
