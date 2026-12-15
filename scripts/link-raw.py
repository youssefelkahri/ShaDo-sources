#!/usr/bin/env python3
"""Links a site's own index (kage/raw/<site>.json, collected by the «فهرس» app on the owner's phone from the source's own
sections) to TMDB -> kage/link/<site>.json. Usage: link-raw.py <site>. Env: TMDB_KEY."""
import json, os, re, sys, time, urllib.parse, urllib.request

KEY = os.environ["TMDB_KEY"]
SITE = sys.argv[1]

# ---- TMDB matching (Arabic and Latin names) ----
def tget(path, **q):
    q["api_key"] = KEY
    for i in range(3):
        try:
            return json.load(urllib.request.urlopen("https://api.themoviedb.org/3/" + path + "?" + urllib.parse.urlencode(q), timeout=15))
        except Exception:
            time.sleep(1 + i)
    return None


NOISE = re.compile(r"^(?:مسلسل|فيلم|انمي|أنمي|برنامج|مسرحية)\s+|\s+(?:مدبلج[ةه]?|مترجم[ةه]?|كامل[ةه]?|اون لاين|اونلاين|بجودة.*|HD|BluRay|WEB-?DL)\s*$", re.I)


def norm(t):
    t = re.sub(r"[ً-ْـ]", "", t.lower())
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه")
    return re.sub(r"[^a-z0-9؀-ۿ]+", " ", t).strip()


def tidy(name):
    prev = None
    while prev != name:
        prev = name; name = NOISE.sub("", name).strip()
    return name


def match(kind, name, year):
    nm = tidy(name)
    yr = (re.findall(r"\b(19\d\d|20\d\d)\b", nm) or [""])[-1] if kind == "movie" else ""
    base = re.sub(r"\b(19\d\d|20\d\d)\b", "", nm).strip() if kind == "movie" else nm
    if not base: return None
    best, bs = None, -99
    # a name mixing Arabic and Latin («ون بيس One Piece»): the Latin run is asked too
    latin = re.sub(r"\s+", " ", re.sub(r"[\u0600-\u06FF]+", " ", base)).strip(" -:")
    queries = [base] + ([latin] if len(latin) >= 4 and latin != base else [])
    for q, lang in [(q, l) for q in queries for l in ("en-US", "ar")]:
        r = tget("search/" + kind, query=q, language=lang) or {}
        for x in (r.get("results") or [])[:10]:
            names = {norm(x.get("name") or x.get("title") or ""), norm(x.get("original_name") or x.get("original_title") or "")}
            if norm(q) not in names: continue
            y = (x.get("first_air_date") or x.get("release_date") or "")[:4]
            sc = 10 + min(x.get("popularity", 0) / 100, 2)
            if yr and y: sc += 3 if y == yr else (1 if abs(int(y) - int(yr)) == 1 else -4)
            if sc > bs: bs, best = sc, x
        if best and bs >= 10: break
    # a film whose year is far from the one in its title is another film (Drive 2024 is not Drive 2011)
    return best if best and (kind == "tv" or bs >= 9) else None



def run():
    raw = json.load(open(f"kage/raw/{SITE}.json", encoding="utf-8"))["items"]
    out_path = f"kage/link/{SITE}.json"
    old = {}
    if os.path.exists(out_path):
        old = {o["srcId"]: o for o in json.load(open(out_path, encoding="utf-8")).get("items", [])}
    items, new = [], 0
    for it in raw:
        link, name = it["h"], (it.get("t") or "").strip()
        kind = "tv" if it.get("ty") == "TvSeries" else "movie"
        if not name or not link: continue
        prev = old.get(link)
        if prev and (prev.get("tmdbId") or prev.get("tried", 0) >= 3):
            items.append(prev); continue
        m = match(kind, name, "")
        new += 1
        items.append({"srcId": link, "srcUrl": link, "page": link, "title": tidy(name),
                      "year": (m.get("first_air_date") or m.get("release_date") or "")[:4] if m else "",
                      "type": kind, "tmdbId": m["id"] if m else None, "poster": m.get("poster_path") if m else None,
                      "rating": round(m.get("vote_average") or 0, 1) if m else 0, "tried": 0 if m else (prev or {}).get("tried", 0) + 1})
        if new % 200 == 0: print(new, flush=True)
    os.makedirs("kage/link", exist_ok=True)
    linked = sum(1 for o in items if o["tmdbId"])
    json.dump({"source": SITE, "total": len(items), "linked": linked, "items": items}, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"{SITE}: total={len(items)} linked={linked} new={new}")


run()
