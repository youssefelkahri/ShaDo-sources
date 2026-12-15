import glob,json,os,sys
out=sys.argv[1] if len(sys.argv)>1 else "all.json"
works={};free=[];srcs={}
for f in sorted(glob.glob("kage/link/*.json")):
    site=os.path.basename(f)[:-5]
    try: d=json.load(open(f,encoding="utf-8"))
    except Exception: continue
    items=d.get("items",[]);srcs[site]=len(items)
    for o in items:
        s={"s":site,"u":o.get("srcUrl"),"i":o.get("srcId"),"n":o.get("title")}
        if o.get("tmdbId"):
            k=(o.get("type"),o["tmdbId"])
            w=works.setdefault(k,{"id":o["tmdbId"],"ty":o.get("type"),"t":o.get("title"),"y":o.get("year"),"p":o.get("poster"),"r":o.get("rating"),"src":[]})
            if not w["p"] and o.get("poster"): w["p"]=o["poster"]
            if not any(x["s"]==site and x["u"]==s["u"] for x in w["src"]): w["src"].append(s)
        else:
            free.append({"t":o.get("title"),"y":o.get("year"),"ty":o.get("type"),"src":[s]})
json.dump({"sources":srcs,"works":list(works.values()),"unlinked":free},open(out,"w",encoding="utf-8"),ensure_ascii=False,separators=(",",":"))
print(len(works),"works",len(free),"unlinked",srcs)
