"""Folds the corrections made by users in the apps (Supabase kage-sync, link_fixes) into kage/link/<site>.json.
A fix says: this source address is really this TMDB work. The item found by its address gets the new work; the app already reads the
same files, and link-raw.py keeps any item that has a tmdbId, so a fix is never undone by a later run."""
import glob, json, os, urllib.request
from urllib.parse import urlparse
URL = "https://axugtwidnzwlfikjxydt.supabase.co/rest/v1/rpc/dar_fix_list"
ANON = os.environ.get("SUPABASE_ANON", "")
req = urllib.request.Request(URL, data=json.dumps({"p_since": "1970-01-01T00:00:00Z"}).encode(),
                             headers={"apikey": ANON, "Authorization": "Bearer " + ANON, "Content-Type": "application/json"})
fixes = json.load(urllib.request.urlopen(req, timeout=30))
print("fixes:", len(fixes))
files = {f: json.load(open(f, encoding="utf-8")) for f in glob.glob("kage/link/*.json")}
index = {}
for f, d in files.items():
    for o in d.get("items", []):
        for k in ("srcUrl", "page", "srcId"):
            if o.get(k): index.setdefault(o[k], (f, o))
host_site = {}
for f, d in files.items():
    for o in d.get("items", [])[:400]:
        h = urlparse(o.get("srcUrl") or "").netloc.lower().removeprefix("www.")
        if h: host_site.setdefault(h, f)
changed, missing, added = set(), 0, 0
OWNER = ("2602EPTC0G",)   # the owner's phone: his correction is taken at once; anybody else's needs a second device with the same answer
for x in fixes:
    art = x["art"]
    if x.get("votes", 1) < 2 and not str(x.get("device", "")).startswith(OWNER): continue
    if not art.startswith("tmdb:"): continue          # AniList / elCinema are not recorded in the index (TMDB only)
    _, kind, tid = art.split(":")
    hit = index.get(x["url"])
    if not hit:
        f = host_site.get(urlparse(x["url"]).netloc.lower().removeprefix("www."))
        if not f: missing += 1; continue
        o = {"srcId": x["url"], "srcUrl": x["url"], "page": x["url"], "title": x.get("name") or "", "year": str(x.get("year") or ""),
             "type": kind, "tmdbId": int(tid), "poster": x.get("poster") if (x.get("poster") or "").startswith("/") else None,
             "rating": 0, "tried": 0, "fixed": True}
        files[f].setdefault("items", []).append(o); index[x["url"]] = (f, o); changed.add(f); added += 1; continue
    f, o = hit
    if o.get("tmdbId") == int(tid) and o.get("type") == kind: continue
    o["tmdbId"] = int(tid); o["type"] = kind; o["tried"] = 0; o["fixed"] = True
    if x.get("year"): o["year"] = str(x["year"])
    if x.get("poster"): o["poster"] = x["poster"] if x["poster"].startswith("/") else o.get("poster")
    changed.add(f)
for f in changed:
    d = files[f]; d["linked"] = sum(1 for o in d["items"] if o.get("tmdbId"))
    json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("changed files:", sorted(changed), "| added:", added, "| no matching site:", missing)
