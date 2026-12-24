"""Public chart metadata only. No authentication, media, previews or project uploads."""
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import build_opener, HTTPRedirectHandler
import argparse
import json
import re
import unicodedata
from roughcut import require, label

UTC=timezone.utc
BILI="https://api.bilibili.com/x/copyright-music-publicity/toplist/"
SOURCES={"douyin":"https://dataxapi.com/zh/tools/hot-search/douyin/music/",
         "bilibili":BILI+"all_period?list_type=1",
         **{"apple-"+x:"https://rss.marketingtools.apple.com/api/v2/"+x+"/music/most-played/50/songs.json"
            for x in ("cn","us")}}
HOURS={"douyin":24,"bilibili":192,"apple-cn":48,"apple-us":48}


class Direct(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def read(url):
    with build_opener(Direct).open(url,timeout=8) as res:
        require(res.headers.get_content_type() in {"application/json","text/html","text/plain"},"非榜单数据")
        data=res.read(1500001)
        require(len(data)<=1500000,"榜单响应过大")
        return data.decode("utf-8-sig")


def key(s):
    return " ".join(unicodedata.normalize("NFKC",s).casefold().split())


def time_at(s):
    t=datetime.fromisoformat(s.replace("Z","+00:00"))
    require(t.tzinfo is not None,"榜期需要明确时区")
    return t.astimezone(UTC)


def fetch(name,reader=read):
    url=SOURCES[name]
    body=reader(url)
    if name=="douyin":
        stamps=re.findall(r"读取于\s*(\d{4})\s*年\s*(\d+)\s*月\s*(\d+)\s*日\s*(\d+):(\d+)",body)
        require(stamps and "抖音音乐榜" in body and "北京时间" in body,"无法核对音乐榜时间")
        t=datetime(*map(int,stamps[0]),tzinfo=timezone(timedelta(hours=8)))
        blocks=re.findall(r'<script type="application/ld\+json">(.*?)</script>',body,re.S)
        lists=[g for b in blocks for g in json.loads(b).get("@graph",[]) if g.get("@type")=="ItemList"]
        require(len(lists)==1,"榜单结构变化")
        songs=[(r["position"],r["name"],"") for r in lists[0]["itemListElement"]]
    elif name=="bilibili":
        periods=json.loads(body)["data"]["list"]
        row=max((x for rows in periods.values() for x in rows),key=lambda x:x["publish_time"])
        t=datetime.fromtimestamp(row["publish_time"],UTC)
        url=BILI+"music_list?list_id="+str(int(row["ID"]))
        songs=[(x["rank"],x["music_title"],x.get("singer") or "") for x in json.loads(reader(url))["data"]["list"]]
    else:
        feed=json.loads(body)["feed"]
        t=parsedate_to_datetime(feed["updated"])
        require(t.tzinfo is not None and feed["id"].startswith(url.split("50/songs")[0]),"地区或时间不符")
        songs=[(i,x["name"],x["artistName"]) for i,x in enumerate(feed["results"],1)]
    return dict(chart=name,at=t.isoformat(),source=url,
                rows=[dict(rank=r,title=s,artist=a) for r,s,a in songs])


def validate(d):
    require(isinstance(d,dict) and label(d.get("chart")) and label(d.get("source"))
            and label(d.get("at")) and isinstance(d.get("rows"),list) and d["rows"],"缺少榜单、时间、出处或歌曲")
    time_at(d["at"])
    ranks=set()
    for x in d["rows"]:
        require(isinstance(x,dict),"榜单行无效")
        require(type(x.get("rank")) is int and x["rank"]>0 and x["rank"] not in ranks
                and label(x.get("title")) and isinstance(x.get("artist",""),str),"榜单名次或曲名无效")
        ranks.add(x["rank"])


def clean(d):
    validate(d)
    return dict(chart=d["chart"],source=d["source"],at=d["at"],
                rows=sorted([dict(rank=x["rank"],title=x["title"],artist=x.get("artist",""))
                             for x in d["rows"]],key=lambda x:x["rank"]))


def refresh(names=None,previous=None,imports=None,now=None,reader=read):
    """A failed refresh retains the original timestamp. No stale ranks in selection."""
    now=now or datetime.now(UTC)
    warnings=[]
    bins={}
    for old in (previous or {}).get("charts",[]):
        d=clean(old)
        if time_at(d["at"])>now:
            warnings.append(d["chart"]+" 旧快照榜期在未来，忽略")
            continue
        for row,original in zip(d["rows"],sorted(old["rows"],key=lambda x:x["rank"])):
            if (type(original.get("previous_rank")) is int and original["previous_rank"]>0
                    and label(original.get("previous_at")) and
                    0<(time_at(d["at"])-time_at(original["previous_at"])).total_seconds()<=HOURS.get(d["chart"],48)*3600):
                row.update(previous_rank=original["previous_rank"],previous_at=original["previous_at"])
        bins[d["chart"]]=d
    def add(d):
        d=clean(d)
        name=d["chart"]
        if time_at(d["at"])>now:
            warnings.append(name+" 榜期在未来，未采用")
            return
        old=bins.get(name)
        if old and time_at(old["at"])>=time_at(d["at"]):
            return
        if old and old["source"]==d["source"] and (time_at(d["at"])-time_at(old["at"])).total_seconds()<=HOURS.get(name,48)*3600:
            for row in d["rows"]:
                same=[r for r in old["rows"] if key(r["title"])==key(row["title"]) and
                      row["artist"] and key(r["artist"])==key(row["artist"])]
                if len(same)==1:
                    row.update(previous_rank=same[0]["rank"],previous_at=old["at"])
        bins[name]=d
    for d in imports or []:
        add(d)
    for name in dict.fromkeys(SOURCES if names is None else names):
        require(name in SOURCES,"只接受内置榜单名")
        try:
            add(fetch(name,reader))
        except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError,OverflowError) as e:
            warnings.append(name+" 刷新失败 "+str(getattr(e,"code",type(e).__name__)))
    charts=[]
    for name,d in bins.items():
        age=(now-time_at(d["at"])).total_seconds()/3600
        if not 0<=age<=HOURS.get(name,48):
            warnings.append(name+" 榜单失效，未参与排序")
            continue
        charts.append(d)
    return dict(checked=now.isoformat(),charts=charts,warnings=warnings)


def popularity(track,charts,preferred):
    """Exact artist + title or an explicit verified binding for title-only charts."""
    matches=[]
    for d in charts:
        name=d["chart"]
        rows=[x for x in d["rows"] if key(x["title"])==key(track["title"])]
        for row in rows:
            if row["artist"]:
                if key(row["artist"])!=key(track["artist"]):
                    continue
            else:
                # Must be manually tied to this precise chart issue + rank.
                if [name,d["at"],row["rank"]] not in track.get("confirmed",[]):
                    continue
            weight=1 if name in preferred else .35
            rise=row["previous_rank"]-row["rank"] if "previous_rank" in row else None
            rank_score=6/(1+(row["rank"]-1)/12)
            matches.append(dict(chart=name,rank=row["rank"],at=d["at"],source=d["source"],rise=rise,
                                bonus=round(weight*min(6,rank_score+min(1,max(0,rise or 0)/10)),3)))
    return max([m["bonus"] for m in matches],default=0),matches


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources",nargs="*",choices=list(SOURCES))
    parser.add_argument("--previous",type=Path)
    parser.add_argument("--add",type=Path,action="append",default=[])
    args=parser.parse_args()
    def load(p):
        return json.loads(p.read_text(encoding="utf-8-sig"))
    result=refresh(args.sources,load(args.previous) if args.previous else None,[load(p) for p in args.add])
    print(json.dumps(result,ensure_ascii=False,indent=2))
