#!/usr/bin/env python3
"""Links the works of PHPMelody sites (Cemafree, Almstba) to TMDB -> kage/link/<site>.json.
The page addresses are exactly what the Kage plugins return (series: <base>/?mkseries=<name>&p=<vid>, film: <base>/watch.php?vid=<vid>).
Env: TMDB_KEY, optional SITES=cemafree,almstba, PAGES=5. Pages already linked are kept, so a night's run only does the new ones."""
import json, os, re, sys, time, urllib.parse, urllib.request
from html.parser import HTMLParser

KEY = os.environ["TMDB_KEY"]
PAGES = int(os.environ.get("PAGES", "5"))
UA = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"

SITES = {
    "cemafree": {"base": "https://cemafree.info", "clean": False,
        "cats": {"arabic-series": "tv", "foreign-series": "tv", "dubbed-series": "tv", "asian-series": "tv", "anime-series": "tv",
                 "foreign-movies": "movie", "arabic-moives": "movie", "asain-films": "movie", "anime-moives": "movie"}},
    "almstba": {"base": "https://www.almstba.tv", "clean": True,
        "cats": {"arabic-series": "tv", "english-series": "tv", "turkish-series": "tv", "dubbed-series": "tv", "asian-series": "tv", "anime-series": "tv",
                 "english-movies": "movie", "arabic-movies": "movie", "turkish-movies": "movie", "asian-movies": "movie", "anime-movies": "movie"}},
}
ORD = {"الأول": 1, "الاول": 1, "الثاني": 2, "الثانى": 2, "الثالث": 3, "الرابع": 4, "الخامس": 5, "السادس": 6, "السابع": 7, "الثامن": 8, "التاسع": 9, "العاشر": 10}
EP = "الحلقة"


def fetch(url, tries=3):
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ar,en;q=0.8"}), timeout=25).read().decode("utf-8", "ignore")
        except Exception:
            time.sleep(1.5 * (i + 1))
    return None


class Anchors(HTMLParser):
    def __init__(self):
        super().__init__(); self.out = []; self.cur = None
    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == "a" and "watch.php?vid=" in (a.get("href") or ""):
            m = re.search(r"vid=([A-Za-z0-9]+)", a["href"]); self.cur = {"vid": m.group(1), "title": (a.get("title") or "").strip()} if m else None
        elif tag == "img" and self.cur is not None and not self.cur["title"]:
            self.cur["title"] = (a.get("alt") or "").strip()
    def handle_endtag(self, tag):
        if tag == "a" and self.cur is not None:
            if self.cur["title"]: self.out.append(self.cur)
            self.cur = None


def clean_site(t):
    t = t.replace("مشاهدة", "").replace("اون لاين", "").replace("اونلاين", "")
    t = re.sub(r"\bHD\b", "", t).replace("مترجمة", "").replace("مترجم", "")
    return re.sub(r"\s+", " ", t).strip()


def strip_season(raw):
    r = re.sub(r"\s*(?:الموسم|الجزء)\s*\S+$", "", raw).strip()
    r = re.sub(r"\s+\d{1,4}$", "", r).strip()
    return r or raw


def series_name(title):
    if EP not in title: return None
    return strip_season(title.split(EP, 1)[0].strip().strip("-").strip())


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


def run(site):
    cfg = SITES[site]; out_path = f"kage/link/{site}.json"
    old = {}
    if os.path.exists(out_path):
        old = {o["srcId"]: o for o in json.load(open(out_path, encoding="utf-8")).get("items", [])}
    seen, items, new, reached = set(), [], 0, 0
    for cat, kind in cfg["cats"].items():
        for page in range(1, PAGES + 1):
            html = fetch(f"{cfg['base']}/category.php?cat={cat}&page={page}")
            time.sleep(0.4)
            if not html: break
            reached += 1
            p = Anchors(); p.feed(html)
            fresh = 0
            for a in p.out:
                t = clean_site(a["title"]) if cfg["clean"] else a["title"]
                sn = series_name(t)
                if kind == "tv":
                    if sn is None: continue
                    name = sn; src = f"{cfg['base']}/?mkseries={urllib.parse.quote_plus(sn)}&p={a['vid']}"
                    sid = f"{cfg['base']}/?mkseries={urllib.parse.quote_plus(sn)}"
                else:
                    if sn is not None: continue
                    name = t; src = f"{cfg['base']}/watch.php?vid={a['vid']}"; sid = src
                if sid in seen: continue
                seen.add(sid); fresh += 1
                prev = old.get(sid)
                if prev and (prev.get("tmdbId") or prev.get("tried", 0) >= 3):
                    items.append(prev); continue
                m = match(kind, name, "")
                new += 1
                items.append({"srcId": sid, "srcUrl": src, "page": src, "title": tidy(name), "year": (m.get("first_air_date") or m.get("release_date") or "")[:4] if m else "",
                              "type": kind, "tmdbId": m["id"] if m else None, "poster": m.get("poster_path") if m else None,
                              "rating": round(m.get("vote_average") or 0, 1) if m else 0, "tried": 0 if m else (prev or {}).get("tried", 0) + 1})
            if fresh == 0: break
    if reached == 0:
        print(f"{site}: unreachable, kept the old file"); return
    os.makedirs("kage/link", exist_ok=True)
    linked = sum(1 for o in items if o["tmdbId"])
    json.dump({"source": site, "total": len(items), "linked": linked, "items": items}, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"{site}: total={len(items)} linked={linked} new={new}")


for s in (os.environ.get("SITES") or ",".join(SITES)).split(","):
    run(s.strip())
