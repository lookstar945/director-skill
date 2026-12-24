#!/usr/bin/env python3
"""Persistent production engine, shared by the CLI and local MCP plugin. Python 3.10+."""
import sys
sys.dont_write_bytecode = True
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import threading
import time
import uuid

import cutreview
import musicprobe
import providers
import roughcut
import sourceview
from production_plan import allocate, compile_plan, digest, timeline, tracks
from roughcut import require, label, probe, run, number, span

ACTIVE={"sending","unknown","queued","claimed"}
GLOBAL={"doctor","plan","allocate"}


def unique(pairs):
    require(len(dict(pairs))==len(pairs),"重复 JSON 键")
    return dict(pairs)


def read(path):
    return json.loads(path.read_text("utf-8-sig"),object_pairs_hook=unique)


def write(path, data):
    stage=path.with_name("."+uuid.uuid4().hex+".tmp")
    with stage.open("x",encoding="utf-8") as out:
        json.dump(data,out,ensure_ascii=False,indent=2,allow_nan=False)
        out.flush()
        os.fsync(out.fileno())
    stage.replace(path)


def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda:f.read(1024*1024),b""):
            h.update(part)
    return h.hexdigest()


def _engine_id():
    """Fingerprint the installed first-party runtime, never the project or credentials."""
    files=sorted(Path(__file__).resolve().parent.glob("*.py"))
    return digest([(p.name,sha(p)) for p in files if not p.name.startswith("test_")])


ENGINE_ID=_engine_id()


def review_changes(old,new):
    """The impact preview and the saved project must agree about stale approvals."""
    fields=("brief","script","direction","locks","shotmap","treatment","inspection",
            "flow","dimensions","combat","transforms","previs","shortform","design",
            "look","voices","vfx","deliver")
    return [k for k in fields if old.get(k)!=new.get(k)]


def reopen_review(cur):
    if cur.get("phase")=="approved":
        cur["phase"]="review"
    for field in ("critique","note"):
        cur.pop(field,None)
    if "signal_review" in cur:
        cur["signal_review"]["pending"]=True
        cur["signal_review"].pop("review_note",None)


def local(base, name):
    require(label(name) and not Path(name).is_absolute(),"请用工程内相对路径")
    p=(base/name).resolve()
    require(base in p.parents,"路径超出工程")
    return p


@contextmanager
def exclusive(base):
    base.mkdir(parents=True,exist_ok=True)
    with local(base,".director-lock").open("a+b") as f:
        try:
            if os.name=="nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            raise ValueError("工程正在运行，请稍后读取") from None
        yield


def info(path, job):
    require(path.is_file() and path.stat().st_size, "缺少有效文件 "+path.name)
    kind=job["kind"]
    meta={"sha256":sha(path)}
    # Reject text playlists masquerading as a downloaded picture or movie.
    with path.open("rb") as f:
        prefix=f.read(512).lstrip()
    require(not prefix.startswith((b"#",b"<",b"ffconcat",b"{",b"[")), "预期本地二进制媒体")
    if kind=="image":
        result=json.loads(run(["ffprobe","-v","error","-protocol_whitelist","file,pipe",
            "-show_entries","stream=width,height,codec_name","-of","json",str(path)]))
        stream=result["streams"][0]
        require(stream["codec_name"] in ("mjpeg","png","webp","bmp","tiff","gif","av1","hevc")
                and min(stream["width"],stream["height"])>0,"无可用图像")
        meta["size"]=[stream["width"],stream["height"]]
    else:
        length,sound=probe(path,"video" if kind=="video" else "audio")
        meta.update(duration=length,audio=sound)
        if kind=="video" and job.get("native"):
            require(sound, "缺原生音轨")
        if job.get("spans"):
            require(length+.001>=job["spans"][-1][1], "实际片长不足以保留表演")
    maps=["-map","0:v:0" if kind in ("image","video") else "0:a:0"]
    if kind=="video":
        maps+=["-map","0:a:0?"]
    run(["ffmpeg","-nostdin","-v","error","-xerror","-protocol_whitelist","file,pipe","-i",str(path),
         *maps,"-sn","-f","null","-"])
    return meta


def routes(source):
    result=providers.profiles()
    for key,cap in source.get("adapters",{}).items():
        require(key not in result and cap.get("driver")=="agent","工程内仅允许声明宿主工具能力")
        result[key]=cap
    return result


def public(p):
    return {k:v for k,v in p.items() if k in
            ("kind","mode","model","driver","images","video","audio","total","min_seconds","max_seconds",
               "durations","native","chars","integer","min_images","audio_only_reference",
             "prompt_format","prompt_bytes","max_shots")}


def packet(j):
    return {k:j[k] for k in ("kind","mode","prompt","options","native","seconds","delivery") if k in j}


def summary(data,graph,order):
    return {k:dict(needs=sorted(graph[k]),request=packet(data["jobs"][k]),refs=data["jobs"][k]["refs"],
                   spans=data["jobs"][k].get("spans",[])) for k in order}


class Project:
    def __init__(self, base, proposed=None):
        self.base=base
        self.path=local(base,"director.json")
        self.mutex=threading.RLock()
        self.db=read(self.path) if self.path.exists() else dict(revision=0,records={},history=[],log=[],outputs=[])
        self.records=self.db["records"]
        self.source=proposed if proposed is not None else self.db.get("plan")
        require(self.source,"尚未建立工程")
        # Unmarked saved v1 plans compiled props as three views. Preserve their signatures.
        old=self.db.get("plan")
        if "prop_default" not in self.source:
            self.source=dict(self.source,prop_default=old.get("prop_default","three") if old else "single")
        self.profiles=routes(self.source)
        self.data,self.graph,self.order=compile_plan(self.source,self.profiles)
        self.jobs=self.data["jobs"]
        self.media=local(base,".cine")
        self.media.mkdir(exist_ok=True)
        self.reconcile(proposed is not None)

    def save(self,event,key=""):
        with self.mutex:
            self.db["log"].append([int(time.time()),key,event])
            write(self.path,self.db)

    def update(self,key,phase,**kw):
        with self.mutex:
            r=self.records[key]
            r.pop("error",None)
            r.update(phase=phase,**kw)
            self.save(phase,key)

    def invalidate(self,names):
        affected=set(names)
        for key in self.order:
            if self.graph[key]&affected:
                affected.add(key)
        for key in affected:
            r=self.records.get(key,{})
            require(r.get("phase") not in ACTIVE,key+" 尚有在途或未知订单，须先查清")
        for key in sorted(affected):
            if key in self.records:
                self.db["history"].append([key,self.records.pop(key)])
        if affected:
            self.db.pop("current",None)
        return affected

    def reconcile(self,change):
        signatures={}
        bad=set(self.records)-self.jobs.keys()
        for key in self.order:
            j=self.jobs[key]
            r=self.records.get(key,{})
            if r.get("phase")=="sending":
                r["phase"]="unknown"
            origin=None
            if "file" in j:
                path=local(self.base,j["file"])
                origin=sha(path) if path.is_file() else None
            profile=self.profiles.get(j.get("route"))
            signatures[key]=digest([j,profile,origin])
            if r.get("signature")!=signatures[key]:
                bad.add(key)
            elif "path" in r:
                path=local(self.base,r["path"])
                if not path.is_file() or r["sha256"]!=sha(path):
                    bad.add(key)
        if bad and not change and any(i in self.records and self.records[i].get("phase")=="approved" for i in bad):
            # Regeneration must remain opt-in after changed or missing bytes.
            self.db["changed"]=sorted(bad)
        dirty=set(bad)
        for key in self.order:
            if self.graph[key]&dirty:
                dirty.add(key)
        # If an input changes mid-order, retain the old receipts until resolved.
        if not change and any(self.records.get(k,{}).get("phase") in ACTIVE for k in dirty):
            self.db["changed"]=sorted(dirty)
            self.db.pop("current",None)
            self.save("await-reconciliation")
            return
        self.invalidate(bad)
        for key in self.order:
            self.records.setdefault(key,dict(signature=signatures[key],phase="pending"))
        if change:
            if self.db.get("plan",{}).get("edit") != self.source.get("edit"):
                self.db.pop("current",None)
            old=self.db.get("plan",{})
            cur=self.db.get("current",{})
            if cur and review_changes(old,self.source):
                reopen_review(cur)
            if "plan" in self.db:
                self.db.setdefault("versions",[]).append(dict(revision=self.db["revision"],plan=self.db["plan"]))
            self.db["revision"]+=1
            self.db.pop("changed",None)
            self.db["plan"]=self.source
        if "current" in self.db:
            cur=self.db["current"]
            out=local(self.base,cur["path"])
            if not out.is_file() or sha(out)!=cur["sha256"]:
                self.db.pop("current")
        if change or bad or self.db!=read(self.path):
            self.save("plan" if change else "open")

    def blocked(self,key):
        return sorted(k for k in self.graph[key] if self.records[k]["phase"]!="approved")

    def status(self):
        status=deepcopy(self.records)
        for key,r in status.items():
            r["waiting"]=self.blocked(key)
            if r["phase"]=="pending" and not r["waiting"] and not self.db.get("changed"):
                j=self.jobs[key]
                r["ready"]="local" if "file" in j else self.profiles[j["route"]]["driver"]
        return dict(project=str(self.base),revision=self.db["revision"],changed=self.db.get("changed",[]),
                    jobs=status,render=self.db.get("current"))

    def inputs(self,key):
        require(not self.blocked(key),key+" 依赖未核实")
        j=self.jobs[key]
        for b in j.get("beats",[]):
            if b.get("voice"):
                require(self.records[b["voice"]]["duration"]<=b["speech"]+b.get("pause",0)+.001,
                        key+" 独立音轨实长超过表演预算，请重排")
        files={tag:local(self.base,self.records[k]["path"]) for tag,k in j["refs"].items()}
        expected={tag:self.records[k]["sha256"] for tag,k in j["refs"].items()}
        require(expected=={t:sha(f) for t,f in files.items()},key+" 附件版本已变")
        return files,expected

    def accept(self,key,path):
        meta=info(path,self.jobs[key])
        self.update(key,"review",path=str(path.relative_to(self.base)),**meta)

    def step(self,key):
        j=self.jobs[key]
        r=self.records[key]
        temp=None
        try:
            if "file" in j:
                path=local(self.base,j["file"])
                if "frame_origin" in j:
                    import framepick
                    framepick.verify(self,j,path)
                self.accept(key,path)
                return
            p=self.profiles[j["route"]]
            if r["phase"]=="pending":
                if p["driver"]=="agent":
                    return
                files,expected=self.inputs(key)
                body,actual=providers.prepare(p,j,files)
                require(expected==actual,key+" 提交与预定附件不符")
                nonce=uuid.uuid4().hex
                self.update(key,"sending",nonce=nonce,slots=actual,endpoint=digest(p),payload_hash=digest(body))
                ident=providers.submit(p,body,nonce)
                self.update(key,"queued",request_id=ident)
            require(r.get("endpoint",digest(p))==digest(p), "入口已变，先恢复原配置核单")
            url=providers.poll(p,r["request_id"],j["kind"])
            if url:
                temp=self.media/(uuid.uuid4().hex+".part")
                suffix=providers.download(p,url,temp,j["kind"])
                path=temp.with_suffix(suffix)
                temp.replace(path)
                try:
                    self.accept(key,path)
                except Exception as exc:
                    self.update(key,"invalid",error=str(exc)[:300],rejected=path.name)
        except providers.Declined as e:
            self.update(key,"failed",error=str(e))
        except Exception as e:
            phase={"sending":"unknown","queued":"queued"}.get(r["phase"],"failed")
            detail=str(e)[:280] if isinstance(e,ValueError) and phase=="failed" else type(e).__name__
            self.update(key,phase,error=detail)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)

    def advance(self,workers,limit,wait):
        require(type(workers)==int and 1<=workers<=8 and type(limit)==int and limit>=0 and 0<=wait<=900,"并发、预算或等待不合法")
        require(not self.db.get("changed") or not limit,"素材变更，先按当前计划重新登记")
        deadline=time.monotonic()+wait
        due=[]
        for key in self.order:
            r=self.records[key]
            if r["phase"]=="queued":
                due.append(key)
            if r["phase"]!="pending" or self.blocked(key):
                continue
            j=self.jobs[key]
            if "file" in j:
                due.append(key)
            elif limit and self.profiles[j["route"]]["driver"]!="agent":
                due.append(key)
                limit-=1
        with ThreadPoolExecutor(max_workers=workers) as pool:
            while due:
                list(pool.map(self.step,due))
                due=[key for key in due if self.records[key]["phase"]=="queued" and "error" not in self.records[key]]
                if not due or time.monotonic()>=deadline:
                    break
                time.sleep(min(4,max(0,deadline-time.monotonic())))

    def claim(self,key):
        j=self.jobs[key]
        require(not self.db.get("changed") and self.records[key]["phase"]=="pending" and
                self.profiles[j["route"]]["driver"]=="agent","仅领取可执行的宿主任务")
        files,expected=self.inputs(key)
        token=uuid.uuid4().hex
        self.update(key,"claimed",nonce=token,slots=expected)
        return dict(ticket=token,**packet(j),model=self.profiles[j["route"]]["model"],
                    files={t:str(path) for t,path in files.items()},sha256=expected)

    def attach(self,key,ticket,file,used):
        r=self.records[key]
        require(r["phase"]=="claimed" and r["nonce"]==ticket,"非当前宿主任务")
        require({k:sha(local(self.base,f)) for k,f in used.items()}==r["slots"],"实际输入与绑定不一致")
        path=local(self.base,file)
        require(path not in self.inputs(key)[0].values() and sha(path) not in r["slots"].values(),
                "不能用参考图代替生成结果")
        self.accept(key,path)

    def resolve(self,key,evidence,request_id=None,no_order=False):
        r=self.records[key]
        require(label(evidence) and r["phase"] in ("unknown","queued","claimed"),"需要在途记录及核查依据")
        if request_id:
            require(r["phase"]=="unknown" and not no_order,"已有订单不可替换")
            providers.receipt(self.profiles[self.jobs[key]["route"]],request_id)
            self.update(key,"queued",request_id=request_id,evidence=evidence)
        else:
            require(no_order is True,"须有未受理或终止依据")
            self.update(key,"failed",evidence=evidence)

    def review(self,items):
        require(items and not self.db.get("changed"),"未提交复核项或输入已变")
        for k,v in items.items():
            r=self.records[k]
            require(r["phase"]=="review" and r["sha256"]==v["sha256"] and label(v["note"])
                    and type(v["accept"])==bool,k+" 请按实物版本提交观察")
        for k,v in items.items():
            self.update(k,"approved" if v["accept"] else "rejected",note=v["note"])

    def reset(self,key,reason):
        require(label(reason) and self.records[key]["phase"] not in ACTIVE,"未查清受理状态或缺原因")
        affected=self.invalidate([key])
        self.reconcile(False)
        self.save("repair "+reason,key)
        return sorted(affected)

    def analyze(self,key,**opts):
        r=self.records[key]
        path=local(self.base,r["path"])
        if self.jobs[key]["kind"]=="music":
            length=opts["length"]
            hit=opts.get("hit")
            require(length>=.1 and (hit is None or 0<=hit<length),"无效试听长度或重音")
            return musicprobe.audition(path,length,hit,opts.get("shape","any"))
        require(self.jobs[key]["kind"]=="video","仅分析视频或配乐")
        folder=self.media/uuid.uuid4().hex
        require("guards" not in opts or "handoff" in opts,"状态比对需要 handoff")
        if "handoff" in opts or "use_frame" in opts:
            import framepick
            require(not ("handoff" in opts and "use_frame" in opts),"先抽帧，再按观察拟稿")
            if "use_frame" in opts:
                return framepick.propose(self,key,path,opts["use_frame"])
            report=framepick.scan(path,folder,opts["handoff"],opts.get("regions"),opts.get("tracks"),opts.get("guards"),self)
            require(report["sha256"]==r["sha256"],"视频已变，重查版本")
            return dict(folder=str(folder.relative_to(self.base)),index=str(folder/"frames.json"),**report)
        n=sourceview.scan(path,folder,opts.get("step",1.),0,None,opts.get("edges",[]))
        return dict(frames=n,index=str(folder/"index.json"))

    def assemble(self,edit):
        """Resolve a shot selection and event-relative cues from approved take lengths."""
        spec=deepcopy(edit)
        clock=0
        positions={}
        actions=[]
        def duration(key):
            r=self.records[key]
            require(r["phase"]=="approved",key+" 尚未复核")
            return r["duration"]
        for item in spec["clips"]:
            key=item["asset"]
            job=self.jobs[key]
            if "src" not in item:
                ranges=spec.get("observed_spans",{}).get(key,job.get("spans"))
                require("file" in job or (ranges and len(ranges)==len(job["beats"])),key+" 实测表演数与计划不符")
                item["src"]=[0,duration(key)] if "file" in job else [ranges[0][0],ranges[-1][1]]
            a,b=span(item["src"])
            require(b<=duration(key)+.001,key+" 选择超出实长")
            clock-=number(item.get("transition",{}).get("duration",0))
            positions[item["id"]]=(a,b,clock)
            if "event" in item:
                require("events" not in item,"事件重复定义")
                item["events"]=[[item.pop("event"),a,b]]
            for event,start,end in item.get("events",[]):
                actions.append((clock+start-a,event))
            clock+=b-a
        spec.setdefault("target",round(clock,6))
        for item in spec.get("voices",[])+spec.get("score",[]):
            length=duration(item["asset"])
            item.setdefault("src",[0,length])
            a,b=span(item["src"])
            require(b<=length+.001,"音源超长")
            if "sync" in item:
                sync=item["sync"]
                start,end,dest=positions[sync["clip"]]
                item.setdefault("at",round(dest+sync["event"]-start-sync["source"]+a,6))
                if "track" in item:
                    item.setdefault("window",[round(dest,6),round(dest+end-start,6)])
            if "cue" in item:
                actions.append((item["at"],item["cue"]))
        spec.setdefault("story",[event for t,event in sorted(actions,key=lambda i:i[0])])
        plan=dict(self.source,edit=spec)
        data,_,_=compile_plan(plan,self.profiles)
        roughcut.plan(timeline(data,self.records),self.base,True)
        return dict(edit=spec,revision=self.db["revision"])

    def check_conformity(self,notes):
        if "conform" in self.data.get("inspection",{}):
            import conform
            table=conform.resolve(self.data)
            conform.sources(table,self.base)
            conform.verify(notes,table)

    def export(self,include_sources=False,include_stems=False):
        """Write a portable directory without tokens, state logs or host file names."""
        import csv
        cur=self.db["current"]
        require(cur["phase"]=="approved","先复核成片")
        self.check_conformity(cur.get("critique",{}))
        folder=local(self.base,cur["path"]).parent
        # Only the current compiled edit determines what can be included.
        spec=timeline(self.data,self.records)
        for item in tracks(spec):
            item["file"]=str(local(self.base,item["file"]))
        require(read(folder/"plan.json")==spec,"渲染剪辑单与当前工程不符，先恢复本版剪辑单")
        require(type(include_sources)==bool and type(include_stems)==bool,"需明确是否可交独立媒体")
        stems={}
        legacy=include_stems and "stems" not in cur
        if include_stems:
            require(not spec.get("video_only"),"纯画面交付没有声音分轨")
            rows=roughcut.plan(spec,self.base,False)[0]
            names=["native.wav"]+[f"{i:03d}-{r['track']}.wav" for i,r in enumerate(rows)
                                  if r["track"]!="picture"]
            for name in names:
                path=folder/name
                require(not path.is_symlink() and path.is_file(),"分轨缺失 "+name)
                if legacy:
                    require(abs(probe(path,"audio")[0]-spec["target"])<.002,"旧分轨长度不符 "+name)
                stems[name]=sha(path)
                require(legacy or stems[name]==cur["stems"].get(name),"分轨已变 "+name)
        out=local(self.base,"delivery-"+uuid.uuid4().hex[:12])
        out.mkdir()
        shutil.copyfile(folder/"review.mp4",out/"film.mp4")
        for name in stems:
            shutil.copyfile(folder/name,out/name)
        files={}
        if include_sources:
            (out/"media").mkdir()
        for item in tracks(spec):
            path=Path(item["file"]).resolve()
            record=self.records[item["asset"]]
            require(path==local(self.base,record["path"]) and sha(path)==record["sha256"],"源文件已变")
            if path not in files:
                name=f"media/{len(files)+1:04d}"+path.suffix
                files[path]=name
                if include_sources:
                    shutil.copyfile(path,out/name)
            item["file"]=files[path]
        write(out/"plan.json",spec)
        rows=roughcut.plan(spec,out,include_sources)[0]
        with (out/"timeline.csv").open("w",encoding="utf-8-sig",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=rows[0].keys())
            writer.writeheader()
            for item,row in zip(tracks(spec),rows):
                row["file"]=item["file"]
                writer.writerow(row)
        inventory={p.relative_to(out).as_posix():sha(p) for p in out.rglob("*") if p.is_file()}
        require(inventory["film.mp4"]==cur["sha256"],"导出副本与成片不符")
        require(all(inventory[name]==value for name,value in stems.items()),"分轨副本与原件不符")
        if include_sources:
            for item in tracks(spec):
                require(inventory[item["file"]]==self.records[item["asset"]]["sha256"],"素材副本与原件不符")
        write(out/"checksums.json",inventory)
        result=dict(directory=str(out),sources=include_sources,stems=include_stems,files=inventory)
        if legacy:
            result["warning"]="旧工程仅核对了预期分轨名和时长，无渲染时摘要，须另听音。"
        return result


    def render(self,heard=None):
        require("edit" in self.data and not self.db.get("changed"),"缺剪辑方案或素材已变")
        spec=timeline(self.data,self.records)
        for i in tracks(spec):
            require(i["verified"],i["id"]+" 须先查看实际内容并复核")
        require(not spec.get("video_only") or heard is None,"纯画面交付不接受实听记录")
        plan=roughcut.plan(spec,self.base,True)
        inputs=[(i["asset"],self.records[i["asset"]]["sha256"]) for i in tracks(spec)]
        fingerprint=digest([spec,inputs,heard])
        media_id=digest([spec,inputs])
        prev=self.db.get("current")
        if prev and "media_id" not in prev:
            # Older projects included the transcript in the only signature.
            old_path=local(self.base,prev["path"]).parent/"plan.json"
            old_spec=deepcopy(spec)
            for item in tracks(old_spec):
                item["file"]=str(local(self.base,item["file"]))
            if old_path.is_file() and read(old_path)==old_spec:
                prev["media_id"]=media_id
        if prev and prev.get("media_id")==media_id:
            # Omitting a transcript must never erase previously observed differences.
            if heard is None or prev["signature"]==fingerprint:
                return prev
            require("lines" in spec,"须提供独立锁定的 lines")
            differences=cutreview.compare(spec["lines"],heard,plan[1])
            path=local(self.base,prev["path"]).parent/"review"/"index.json"
            report=read(path)
            report.update(dialogue="按句对照，口型、表演与音色另核",differences=differences)
            write(path,report)
            prev.update(signature=fingerprint,media_id=media_id,transcript_checked=True,
                        phase="differences" if differences else "review",
                        differences=differences,transcript=report["dialogue"])
            reopen_review(prev)
            self.db["outputs"].append(deepcopy(prev))
            self.save("transcript")
            return prev
        folder=self.media/uuid.uuid4().hex
        roughcut.render(spec,*plan,folder)
        movie=folder/"review.mp4"
        audit=cutreview.inspect(spec,self.base,movie,folder/"review",heard)
        out=dict(path=str(movie.relative_to(self.base)),sha256=sha(movie),signature=fingerprint,
                 media_id=media_id,transcript_checked=heard is not None,
                 phase="differences" if audit["differences"] else "review",duration=audit["duration"],
                 frames=audit["frames"],transcript=audit["dialogue"],differences=audit["differences"])
        if "signals" in audit:
            from recheck import summary as signal_summary
            out["signal_review"]=signal_summary(audit["signals"])
        names=["native.wav"]+[f"{i:03d}-{r['track']}.wav" for i,r in enumerate(plan[0])
                              if r["track"]!="picture"]
        out["stems"]={} if spec.get("video_only") else {name:sha(folder/name) for name in names}
        self.db["outputs"].append(deepcopy(out))
        self.db["current"]=out
        self.save("render")
        return out

    def finish(self,sha256,note,critique=None):
        cur=self.db["current"]
        require(cur["phase"]=="review" and sha256==cur["sha256"] and label(note),"请对照实片复核，先处理差异")
        require(all(self.records[k]["phase"]=="approved" for k in self.source.get("deliver",[])),
                "另交素材尚未复核")
        movie=local(self.base,cur["path"])
        require(movie.is_file() and sha(movie)==sha256,"成片文件已变更")
        targets=self.data.get("inspection",{}).get("targets")
        if targets is not None or critique is not None:
            from critique import assess
            require(targets and isinstance(critique,dict),"请按当前成片和 inspection.targets 提供审片依据")
            unresolved=assess(critique,targets,sha256,cur["duration"])
            require(not unresolved,"审片仍需处理 "+str(unresolved))
            self.check_conformity(critique)
            cur["critique"]=deepcopy(critique)
        if "signal_review" in cur:
            cur["signal_review"]["pending"]=False
            cur["signal_review"]["review_note"]=note
        cur.update(phase="approved",note=note)
        self.save("finish")
        return cur


def execute(action,base=None,**args):
    if action=="doctor":
        installed=_engine_id()
        return dict(engine_id=ENGINE_ID,installed_engine_id=installed,restart_required=installed!=ENGINE_ID,
                    python=sys.version.split()[0],ffmpeg=shutil.which(os.environ.get("CINE_FFMPEG") or "ffmpeg"),ffprobe=shutil.which("ffprobe"),
                    routes={k:dict(public(p),configured=bool(os.getenv(p.get("env") or "CINE_TOKEN")
                                  or p.get("anonymous"))) for k,p in providers.profiles().items()})
    if action=="allocate":
        return allocate(**args)
    if action=="plan":
        return summary(*compile_plan(args["plan"],routes(args["plan"])))
    require(base,"需要工程路径")
    base=Path(base).resolve()
    with exclusive(base):
        path=base/"director.json"
        if action=="run":
            require(type(args.get("submit",0)) is int and args.get("submit",0)>=0,
                    "提交数必须是非负整数，不能用布尔值授权")
        if action=="create":
            require(not path.exists(),"工程已存在，请读状态后按版本更新")
        elif action=="revise":
            require(type(args.get("revision")) is int and path.is_file() and
                    read(path)["revision"]==args["revision"], "版本冲突")
        if action in ("create","revise"):
            require(isinstance(args["plan"],dict),"缺少工程对象")
        if action=="read":
            return read(local(base,"director.json"))
        pr=Project(base,args["plan"] if action in ("create","revise") else None)
        if action in ("create","revise","status"):
            return pr.status()
        if "inspection" in pr.data:
            import inspection
            if action=="claim" or (action=="run" and args.get("submit",0)>0):
                inspection.gate(pr.data,"shoot",report=pr.data["_inspection"])
            if action in ("finish","export"):
                inspection.gate(pr.data,"finish",report=pr.data["_inspection"])
                if pr.data["inspection"].get("require_heard"):
                    require(pr.db.get("current",{}).get("transcript_checked") and
                            not pr.db["current"].get("differences"),"请提交本版实听记录并处理台词差异")
        if action=="run":
            pr.advance(args.get("workers",2),args.get("submit",0),args.get("wait",0))
        elif action in ("claim","attach","resolve","review","reset","analyze","assemble","render","finish","export"):
            result=getattr(pr,action)(**args)
            if result is not None:
                return result
        else:
            raise ValueError("未知操作")
        return pr.status()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=sorted(GLOBAL|{"create","revise","run","claim","attach","resolve",
                         "status","read","review","reset","analyze","assemble","render","finish","export"}))
    parser.add_argument("project",nargs="?",type=Path)
    parser.add_argument("--input",help="JSON object file, or - for stdin")
    args=parser.parse_args()
    try:
        params=(json.load(sys.stdin,object_pairs_hook=unique) if args.input=="-" else
                read(Path(args.input)) if args.input else {})
        print(json.dumps(execute(args.action,args.project,**params),ensure_ascii=False,indent=2))
    except Exception as exc:
        sys.exit(f"{type(exc).__name__} {exc}")
