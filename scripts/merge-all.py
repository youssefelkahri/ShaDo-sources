import glob,json,os,re,sys
ORD={"الاول":1,"الأول":1,"الاولى":1,"الأولى":1,"الثاني":2,"الثانى":2,"الثانية":2,"الثالث":3,"الثالثة":3,"الرابع":4,"الرابعة":4,"الخامس":5,"الخامسة":5,"السادس":6,"السادسة":6,"السابع":7,"السابعة":7,"الثامن":8,"الثامنة":8,"التاسع":9,"التاسعة":9,"العاشر":10,"العاشرة":10}
def season(t):
    t=t or ""
    m=re.search(r"(?:الموسم|الجزء|موسم|جزء)\s*(\d+|[\u0621-\u064a]+)",t)
    if m:
        g=m.group(1);return int(g) if g.isdigit() else ORD.get(g)
    m=re.search(r"(?i)\b(?:season|part)\s*(\d+)\b",t) or re.search(r"(?i)\bS(\d{1,2})\b",t)
    return int(m.group(1)) if m else None
out=sys.argv[1] if len(sys.argv)>1 else "all.json"
works={};free=[];srcs={}
for f in sorted(glob.glob("kage/link/*.json")):
    site=os.path.basename(f)[:-5]
    try: d=json.load(open(f,encoding="utf-8"))
    except Exception: continue
    items=d.get("items",[]);srcs[site]=len(items)
    for o in items:
        s={"s":site,"u":o.get("srcUrl"),"i":o.get("srcId"),"n":o.get("title"),"se":(lambda n: n if n and 1<=n<=30 else None)(season(o.get("title"))) if o.get("type")!="movie" else None}
        if o.get("tmdbId"):
            k=(o.get("type"),o["tmdbId"])
            w=works.setdefault(k,{"id":o["tmdbId"],"ty":o.get("type"),"t":o.get("title"),"y":o.get("year"),"p":o.get("poster"),"r":o.get("rating"),"src":[]})
            if not w["p"] and o.get("poster"): w["p"]=o["poster"]
            if not any(x["s"]==site and x["u"]==s["u"] for x in w["src"]): w["src"].append(s)
        else:
            free.append({"t":o.get("title"),"y":o.get("year"),"ty":o.get("type"),"src":[s]})
json.dump({"sources":srcs,"works":list(works.values()),"unlinked":free},open(out,"w",encoding="utf-8"),ensure_ascii=False,separators=(",",":"))
print(len(works),"works",len(free),"unlinked",srcs)
