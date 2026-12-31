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

import watch
import cutreview
import musicprobe
import providers
from providers import packet
import roughcut
import sourceview
from project_io import unique, read, write, publish_directory
from production_plan import plan_defaults, allocate, compile_plan, digest, timeline, tracks
import speech_direction
from roughcut import require, label, probe, run, number, span

ACTIVE={"sending","unknown","queued","claimed"}
GLOBAL={"doctor","plan","allocate"}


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
            "flow","moments","dimensions","combat","transforms","previs","shortform","design",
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
             "prompt_format","prompt_bytes","max_shots","syntax")}


def summary(data,graph,order):
    def request(j):
        profile=data.get("adapters",{}).get(j.get("route"))
        # Keep the existing request object stable. The host packet already uses its own labels.
        preview=providers.wire_view(j,profile)
        if profile is not None:
            preview.pop("wire_prompt",None)
        return dict(request=packet(j,profile),**preview)
    return {k:dict(needs=sorted(graph[k]),**request(data["jobs"][k]),refs=data["jobs"][k]["refs"],
                   spans=data["jobs"][k].get("spans",[]),
                   **({"capture":data["jobs"][k]["_capture"]} if "_capture" in data["jobs"][k] else {}),
                   **({"check_seams":data["jobs"][k]["_seams"]} if "_seams" in data["jobs"][k] else {}))
            for k in order}


class Project:
    def __init__(self, base, proposed=None, *, entry=None):
        self.base=base
        self.path=local(base,"director.json")
        self.mutex=threading.RLock()
        self.db=read(self.path) if self.path.exists() else dict(revision=0,records={},history=[],log=[],outputs=[])
        if entry is not None:
            self.db["public_entry"]=entry
        self.records=self.db["records"]
        self.source=proposed if proposed is not None else self.db.get("plan")
        require(self.source,"尚未建立工程")
        self.source=plan_defaults(self.source,self.db.get("plan"))
        self.profiles=routes(self.source)
        self.performance={}
        self.data,self.graph,self.order=compile_plan(
            self.source,self.profiles,records=self.records,performance=self.performance,
            workflow=self.db.get("workflow") if proposed is not None else None)
        self.jobs=self.data["jobs"]
        self.media=local(base,".cine")
        self.media.mkdir(exist_ok=True)
        self.reconcile(proposed is not None)
        self.watch_wait=watch.held(self)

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
        # A profile can change between confirm and dispatch, with no plan revision.
        # Only the affected keys lose their grant. Never transfer a free count.
        wf=self.db.get("workflow",{})
        grants=wf.get("grant_keys",[])
        if affected.intersection(grants):
            wf["grant_keys"]=[k for k in grants if k not in affected]
            wf["remaining"]=min(wf["remaining"],len(wf["grant_keys"]))
        if affected and self.data.get("shotmap",{}).get("shared_frames"):
            import handoffplan
            for target in handoffplan.recheck(self.data,affected):
                receipt=self.records.get(target,{})
                if receipt.get("phase")=="approved":
                    receipt["phase"]="review"
                    receipt.pop("observed_states",None)
                    receipt.pop("note",None)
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
        dirty=set(bad)
        for key in self.order:
            if self.graph[key]&dirty:
                dirty.add(key)
        # Losing an unapproved return must not silently authorize a replacement order either.
        if not change and any(self.records.get(k,{}).get("phase") not in (None,"pending") for k in dirty):
            self.db["changed"]=sorted(set(self.db.get("changed",[]))|dirty)
        # If an input changes mid-order, retain the old receipts until resolved.
        if not change and any(self.records.get(k,{}).get("phase") in ACTIVE for k in dirty):
            self.db.pop("current",None)
            # A read-only next must not rotate a ticket while waiting for the same receipt.
            if self.db!=read(self.path):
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
        return sorted({k for k in self.graph[key] if self.records[k]["phase"]!="approved"} |
                      (set(self.watch_wait.get(key,[]))-{key}))

    def status(self):
        status=deepcopy(self.records)
        for key,r in status.items():
            r["waiting"]=self.blocked(key)
            if key in self.data.get("_style_review",{}):
                r["style_review"]=self.data["_style_review"][key]
            if key in self.watch_wait:
                r["watch_wait"]=self.watch_wait[key]
            if self.jobs[key]["kind"]=="video" and r["phase"]=="review":
                checks=watch.checklist(self.data,key,self.db.get("workflow",{}).get("decisions",{}).get("story"))
                if checks:
                    r["watch_list"]=checks
            if self.jobs[key].get("_seams"):
                r["check_seams"]=self.jobs[key]["_seams"]
            if r["phase"]=="pending" and not r["waiting"] and not self.db.get("changed"):
                j=self.jobs[key]
                if "_capture" in j:
                    r["capture"]=j["_capture"]
                else:
                    r["ready"]="local" if "file" in j else self.profiles[j["route"]]["driver"]
        return dict(project=str(self.base),revision=self.db["revision"],changed=self.db.get("changed",[]),
                    jobs=status,render=self.db.get("current"))

    def inputs(self,key,receiving=False):
        waiting=self.blocked(key)
        require(not waiting or (receiving and all(self.records[k].get("watch_hold") for k in waiting)),
                key+" 依赖未核实")
        j=self.jobs[key]
        for b in j.get("beats",[]):
            if b.get("voice"):
                duration=self.records[b["voice"]]["duration"]
                if "voice_src" in b:
                    speech_direction.voice_slice(b,self.jobs[b["voice"]],duration)
                else:
                    require(duration<=b["speech"]+b.get("pause",0)+.001,
                            key+" 独立音轨实长超过表演预算，请重排")
        files={tag:local(self.base,self.records[k]["path"]) for tag,k in j["refs"].items()}
        expected={tag:self.records[k]["sha256"] for tag,k in j["refs"].items()}
        require(expected=={t:sha(f) for t,f in files.items()},key+" 附件版本已变")
        if j["kind"]=="video" and providers.TRACK_SLOT.search(j.get("prompt","")):
            cap=self.profiles[j["route"]]
            linked=providers.source_audio(j["prompt"],j["refs"],cap.get("syntax"),cap.get("mode"))
            for tag in linked.values():
                require(self.records[j["refs"][tag]].get("audio") is True,
                        key+" "+tag+" 缺核实过的同步音轨，先检查源片")
        return files,expected

    def accept(self,key,path):
        meta=info(path,self.jobs[key])
        self.update(key,"review",path=str(path.relative_to(self.base)),**meta)

    def receipt_profile(self,key):
        job=self.jobs[key]
        profile=self.profiles[job["route"]]
        record=self.records[key]
        # A legacy order without an endpoint is bound by its original job signature.
        matches=(record["endpoint"]==digest(profile) if "endpoint" in record else
                 record.get("signature")==digest([job,profile,None]))
        require(matches,"入口已变，先恢复原配置核单")
        return profile

    def check_receipt(self,key,ident):
        with self.mutex:
            profile=self.receipt_profile(key)
            providers.receipt(profile,ident)
            endpoint=digest(profile)
            for other,row in self.records.items():
                if other==key or row.get("request_id")!=ident or row["phase"]=="failed":
                    continue
                owner=row.get("endpoint")
                if owner is None:
                    owner=digest(self.receipt_profile(other))
                require(owner!=endpoint,"该入口回执已属于另一任务，先核单")
            return profile

    def bind_receipt(self,key,ident,**details):
        with self.mutex:
            profile=self.check_receipt(key,ident)
            self.update(key,"queued",request_id=ident,endpoint=digest(profile),**details)

    def replay_blocked(self,key):
        """Compare actual creative inputs, not job names, approvals, provider or budget."""
        j=self.jobs[key]
        slots={tag:self.records[k].get("sha256") for tag,k in j["refs"].items()}
        signature=digest([packet(j),slots])
        return any(row.get("refused_input")==signature for _,row in self.db["history"])

    def refusal(self,key,review):
        row=self.records[key]
        return dict(content_review=review,refused_input=digest([packet(self.jobs[key]),row.get("slots",{})]))

    def step(self,key):
        j=self.jobs[key]
        r=self.records[key]
        temp=None
        require(r["phase"] in ("pending","queued"),"仅执行待办或已登记的在途订单")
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
                require(not self.replay_blocked(key),"已拒绝该请求，先核对并实质改拍")
                body,actual=providers.prepare(p,j,files)
                require(expected==actual,key+" 提交与预定附件不符")
                nonce=uuid.uuid4().hex
                self.update(key,"sending",nonce=nonce,slots=actual,endpoint=digest(p),payload_hash=digest(body))
                ident=providers.submit(p,body,nonce)
                self.bind_receipt(key,ident)
            p=self.check_receipt(key,r["request_id"])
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
        except providers.ContentDeclined as e:
            self.update(key,"failed",error=str(e),**self.refusal(key,e.review))
        except providers.Declined as e:
            self.update(key,"failed",error=str(e))
        except Exception as e:
            phase={"sending":"unknown","queued":"queued"}.get(r["phase"],"failed")
            detail=str(e)[:280] if isinstance(e,ValueError) and phase=="failed" else type(e).__name__
            self.update(key,phase,error=detail)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)

    def advance(self,workers,limit,wait,*,only=None):
        require(type(workers)==int and 1<=workers<=8 and type(limit)==int and limit>=0 and 0<=wait<=900,"并发、预算或等待不合法")
        require(not self.db.get("changed") or not limit,"素材变更，先按当前计划重新登记")
        deadline=time.monotonic()+wait
        due=[]
        for key in self.order:
            if only is not None and key!=only:
                continue
            r=self.records[key]
            if r["phase"]=="queued":
                due.append(key)
            if r["phase"]!="pending" or self.db.get("changed") or self.blocked(key):
                continue
            j=self.jobs[key]
            if "_capture" in j:
                continue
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
        require(not self.replay_blocked(key),"已拒绝该请求，先核对并实质改拍")
        profile=self.profiles[j["route"]]
        speech_direction.check_h3(key,j,self.jobs,profile)
        request=packet(j,profile)
        if request.get("prompt")!=j.get("prompt"):
            request["labels"]=providers.slot_names(j["refs"],profile["syntax"],profile.get("mode"))
        token=uuid.uuid4().hex
        self.update(key,"claimed",nonce=token,slots=expected)
        return dict(ticket=token,**request,model=profile["model"],
                    files={t:str(path) for t,path in files.items()},sha256=expected)

    def attach(self,key,ticket,file,used):
        r=self.records[key]
        require(r["phase"]=="claimed" and r["nonce"]==ticket,"非当前宿主任务")
        require({k:sha(local(self.base,f)) for k,f in used.items()}==r["slots"],"实际输入与绑定不一致")
        path=local(self.base,file)
        require(path not in self.inputs(key,receiving=True)[0].values() and sha(path) not in r["slots"].values(),
                "不能用参考图代替生成结果")
        self.accept(key,path)

    def resolve(self,key,evidence,request_id=None,no_order=False,content_declined=False):
        r=self.records[key]
        require(label(evidence) and r["phase"] in ("unknown","queued","claimed"),"需要在途记录及核查依据")
        require(type(content_declined) is bool and (not content_declined or
                (r["phase"]=="claimed" and no_order is True and not request_id)),
                "仅对宿主已明确拒绝且确认无在途的任务登记")
        if request_id:
            require(r["phase"]=="unknown" and not no_order,"已有订单不可替换")
            self.bind_receipt(key,request_id,evidence=evidence)
        else:
            require(no_order is True,"须有未受理或终止依据")
            details=self.refusal(key,dict(source="host")) if content_declined else {}
            self.update(key,"failed",evidence=evidence,**details)

    def review(self,items):
        import handoffplan
        require(items and not self.db.get("changed"),"未提交复核项或输入已变")
        for k,v in items.items():
            r=self.records[k]
            require(r["phase"]=="review" and r["sha256"]==v["sha256"] and label(v["note"])
                    and type(v["accept"])==bool,k+" 请按实物版本提交观察")
            if v["accept"]:
                require(not set(self.watch_wait.get(k,[]))-{k},k+" 先处理上游视觉复核")
                if r.get("watch_hold"):
                    require(v.get("resolve_watch")==r["watch_hold"]["id"] and
                            r["watch_hold"]["sha256"]==v["sha256"],k+" 须逐项核实视觉复核并提交对应 resolve_watch")
            handoffplan.review(self.jobs[k],v,k)
            join=self.data.get("shotmap",{}).get("shared_frames",{}).get(k)
            if join and v["accept"]:
                source=join["source"]
                require(self.records[source]["phase"]=="approved" or items.get(source,{}).get("accept") is True,
                        k+" 共帧可并行拍，需先或同时复核前镜")
        # Commit the review as one unit, retaining per-job history and watch evidence.
        with self.mutex:
            rows=self.records.copy()
            events=[]
            for k,v in items.items():
                row=rows[k]=deepcopy(rows[k])
                if v["accept"]:
                    if self.jobs[k].get("_seams"):
                        row["observed_states"]=deepcopy(v["observed_states"])
                    if row.get("watch_hold"):
                        row.setdefault("watch_history",[]).append(dict(hold=row.pop("watch_hold"),note=v["note"]))
                phase="approved" if v["accept"] else "rejected"
                row.pop("error",None)
                row.update(phase=phase,note=v["note"])
                if "workflow" in self.db and not v["accept"]:
                    import visual_gate
                    row["recipe"]=visual_gate.recipe(self,k)
                if "workflow" in self.db and "observed" in v:
                    row["observed"]=deepcopy(v["observed"])
                if "workflow" in self.db and "effect" in v:
                    row["effect"]=deepcopy(v["effect"])
                if "workflow" in self.db and "carry_seen" in v:
                    row["carry_seen"]=deepcopy(v["carry_seen"])
                if "workflow" in self.db and v["accept"]:
                    for field in ("usable_for","checks_seen","peer_seen","color_seen","coverage_seen","story_seen","identity_seen"):
                        if field in v:
                            row[field]=deepcopy(v[field])
                events.append([int(time.time()),k,phase])
            write(self.path,dict(self.db,records=rows,log=self.db["log"]+events))
            self.records.update(rows)
            self.db["log"].extend(events)
        self.watch_wait=watch.held(self)

    def reset(self,key,reason):
        require(label(reason) and self.records[key]["phase"] not in ACTIVE,"未查清受理状态或缺原因")
        require("content_review" not in self.records[key],"明确内容拒绝，不能重置原版重投")
        affected=self.invalidate([key])
        self.reconcile(False)
        self.watch_wait=watch.held(self)
        self.save("repair "+reason,key)
        return sorted(affected)

    def analyze(self,key,**opts):
        r=self.records[key]
        if "cast_check" in opts:
            import castcheck
            require(set(opts)=={"cast_check"},"局部对照须单独调用")
            return castcheck.inspect(self,key,opts["cast_check"])
        path=local(self.base,r["path"])
        if "style_check" in opts:
            import styleproof
            require(set(opts)=={"style_check"},"画风复核须单独调用")
            return styleproof.inspect(self,key,self.media/uuid.uuid4().hex,opts["style_check"])
        if self.jobs[key]["kind"]=="music":
            length=opts["length"]
            hit=opts.get("hit")
            require(length>=.1 and (hit is None or 0<=hit<length),"无效试听长度或重音")
            return musicprobe.audition(path,length,hit,opts.get("shape","any"))
        require(self.jobs[key]["kind"]=="video","仅分析视频或配乐")
        folder=self.media/uuid.uuid4().hex
        auto="auto_watch" in opts
        confirm="confirm_watch" in opts
        enforce=opts.pop("enforce_watch",confirm)
        require(type(enforce) is bool,"enforce_watch 需布尔值")
        if auto:
            require(opts["auto_watch"] is True and set(opts)<={"auto_watch","handoff"},"自动找框只配合 handoff")
            if "handoff" not in opts:
                opts["handoff"]=watch.window(self,key)
        if confirm:
            require(set(opts)=={"confirm_watch"} and enforce,"请单独确认检查框，异常将暂停继承")
            opts["handoff"],opts["guards"]=watch.bind(self,key,opts["confirm_watch"])
        require(not enforce or (opts.get("guards") and r.get("phase") in ("review","approved")
                and not self.db.get("changed")),"登记视觉复核需有效回片和检查项")
        require("guards" not in opts or "handoff" in opts,"状态比对需要 handoff")
        modes={"handoff","use_frame","use_frames"} & opts.keys()
        if modes:
            import framepick
            require(len(modes)==1,"先抽帧，再按观察拟稿")
            if "use_frames" in opts:
                return framepick.batch(self,key,path,opts["use_frames"])
            if "use_frame" in opts:
                return framepick.propose(self,key,path,opts["use_frame"])
            report=framepick.scan(path,folder,opts["handoff"],opts.get("regions"),opts.get("tracks"),opts.get("guards"),self,key,auto)
            require(report["sha256"]==r["sha256"],"视频已变，重查版本")
            relative=str(folder.relative_to(self.base))
            if enforce and report.get("repair"):
                report["watch_hold"]=watch.pause(self,key,report,relative)
            return dict(folder=relative,index=str(folder/"frames.json"),**report)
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
            require(r["phase"]=="approved" and key not in self.watch_wait,key+" 尚未复核")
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
        data,_,_=compile_plan(plan,self.profiles,records=self.records,workflow=self.db.get("workflow"))
        roughcut.plan(timeline(data,self.records),self.base,True)
        return dict(edit=spec,revision=self.db["revision"])

    def check_conformity(self,notes):
        if "conform" in self.data.get("inspection",{}):
            import conform
            table=conform.resolve(self.data)
            conform.sources(table,self.base)
            conform.verify(notes,table)

    def export_plan(self,folder,cur):
        """Use only current local paths. A relocated v1 manifest may differ by one root."""
        spec=timeline(self.data,self.records)
        original=read(folder/"plan.json")
        sources=list(tracks(spec))
        inputs=[(i["asset"],self.records[i["asset"]]["sha256"]) for i in sources]
        relative=[Path(i["file"]) for i in sources]
        identity=digest([spec,inputs])
        for item in sources:
            item["file"]=str(local(self.base,item["file"]))
        if original==spec:
            return spec,False
        message="渲染剪辑单与当前工程不符，先恢复本版剪辑单"
        require(cur.get("media_id")==identity,message)
        # Never stat, resolve or open an old path. Match only its lexical suffix.
        roots=set()
        try:
            prior=list(tracks(original))
            require(len(prior)==len(sources),message)
            for saved,actual,suffix in zip(prior,sources,relative):
                name=Path(saved["file"])
                require(name.is_absolute() and ".." not in name.parts and suffix.parts and
                        not suffix.anchor and ".." not in suffix.parts,message)
                root=name.parents[len(suffix.parts)-1]
                require(root/suffix==name,message)
                roots.add(root)
                saved["file"]=actual["file"]
        except (KeyError,IndexError,TypeError,AttributeError):
            raise ValueError(message) from None
        require(len(roots)==1 and original==spec,message)
        return spec,True

    def export(self,include_sources=False,include_stems=False):
        """Write a portable directory without tokens, state logs or host file names."""
        import csv
        cur=self.db["current"]
        require(cur["phase"]=="approved","先复核成片")
        self.check_conformity(cur.get("critique",{}))
        folder=local(self.base,cur["path"]).parent
        # Only the current compiled edit determines what can be included.
        spec,relocated=self.export_plan(folder,cur)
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
        destination=out
        with publish_directory(destination) as out:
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
        result=dict(directory=str(destination),sources=include_sources,stems=include_stems,files=inventory)
        if relocated:
            result["relocated"]=True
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
        destination=self.media/uuid.uuid4().hex
        with publish_directory(destination) as folder:
            roughcut.render(spec,*plan,folder)
            movie=folder/"review.mp4"
            audit=cutreview.inspect(spec,self.base,movie,folder/"review",heard)
            out=dict(path=str((destination/movie.name).relative_to(self.base)),sha256=sha(movie),signature=fingerprint,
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


def public_entry(plan, standalone):
    generated=[j for j in plan["jobs"].values() if "file" not in j]
    if not generated:
        return "import"
    require(standalone is True and len(generated)==1,
            "新影片及配套素材请先 begin。standalone 只允许一个独立生成任务，可带已有文件")
    return "standalone"


def public_execute(action,base=None,**args):
    """Desktop and CLI entry. Preserve standalone jobs and existing v1 projects."""
    if action=="create":
        args["entry"]=public_entry(args["plan"],args.pop("standalone",False))
    return execute(action,base,**args)


def execute(action,base=None,**args):
    if action=="doctor":
        import prompt_atlas
        installed=_engine_id()
        atlas=digest([(p.name,sha(p) if p.is_file() else None) for p in (*prompt_atlas.TABLES,prompt_atlas.MODEL_TABLE)])
        return dict(engine_id=ENGINE_ID,installed_engine_id=installed,restart_required=installed!=ENGINE_ID,atlas_id=atlas,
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
        path=local(base,"director.json")
        import conductor
        if action in conductor.COMMANDS:
            return conductor.dispatch(sys.modules[__name__],base,path,action,args)
        if path.exists() and action!="read":
            saved=read(path)
            if "workflow" in saved:
                require(action in ("status","analyze","assemble","export","resolve","attach"),
                        "导演托管工程请用 next 领取任务、submit 交回结果")
                if action=="export":
                    require(conductor.dispatch(sys.modules[__name__],base,path,"next",{})["task"]=="done",
                            "导演流程尚未终验")
                if action=="status" and "plan" not in saved:
                    return conductor.dispatch(sys.modules[__name__],base,path,"next",{})
        if action=="run":
            require(type(args.get("submit",0)) is int and args.get("submit",0)>=0,
                    "提交数必须是非负整数，不能用布尔值授权")
        if action=="create":
            require(not path.exists(),"工程已存在，请读状态后按版本更新")
        elif action=="revise":
            require(type(args.get("revision")) is int and path.is_file() and
                    saved["revision"]==args["revision"], "版本冲突")
            if "public_entry" in saved:
                single=saved["public_entry"]=="standalone" or args.get("standalone") is True
                args["entry"]=public_entry(args["plan"],single)
        if action in ("create","revise"):
            require(isinstance(args["plan"],dict),"缺少工程对象")
        if action=="read":
            return read(local(base,"director.json"))
        pr=(Project(base,args["plan"],entry=args.get("entry"))
            if action in ("create","revise") else Project(base))
        if action in ("create","revise","status"):
            status=pr.status()
            if "workflow" in pr.db:
                for row in status["jobs"].values():
                    row.pop("ready",None)
                status["workflow"]=conductor.next_task(pr.db,pr)
            return status
        return perform(pr,action,args)


def perform(pr,action,args,*,only=None):
    """Common execution and inspection gates. Caller owns the project lock."""
    if action in ("render","finish","export"):
        require(not watch.output_affected(pr),"成片涉及未解决的视觉复核")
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
        pr.advance(args.get("workers",2),args.get("submit",0),args.get("wait",0),only=only)
    elif action in ("claim","attach","resolve","review","reset","analyze","assemble","render","finish","export"):
        result=getattr(pr,action)(**args)
        if result is not None:
            return result
    else:
        raise ValueError("未知操作")
    return pr.status()


def connection(agent):
    """Print a mergeable stdio fragment for this interpreter. Never mutate host profiles."""
    cmd=os.path.abspath(sys.executable)
    args=["-B","-X","utf8",str(Path(__file__).resolve().with_name("director_mcp.py"))]
    config=dict(command=cmd,args=args)
    if agent=="codex":
        return ("[mcp_servers.director]\ncommand = "+json.dumps(cmd,ensure_ascii=False)+
                "\nargs = "+json.dumps(args,ensure_ascii=False))
    if agent=="dsh":
        plugin=dict(id="mcp-cinematic-director",name="@deepseek-ai/dsh-mcp-client",
                    config=dict(serverName="director",transport="stdio",**config))
        # A YAML block sequence works as a standalone overlay or an extra list item.
        return "- insert:\n    - "+json.dumps(plugin,ensure_ascii=False)
    require(agent in ("claude","gemini"),"请选择客户端")
    if agent=="claude":
        config["type"]="stdio"
    return json.dumps(dict(mcpServers=dict(director=config)),ensure_ascii=False,indent=2)


if __name__=="__main__":
    import conductor
    # CLI pipes and BOM-prefixed Windows JSON files use the same UTF-8 contract.
    if sys.stdin and not sys.stdin.isatty():
        sys.stdin.reconfigure(encoding="utf-8-sig")
    if sys.stdout and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    if sys.stderr and not sys.stderr.isatty():
        sys.stderr.reconfigure(encoding="utf-8")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=sorted(GLOBAL|conductor.COMMANDS|{"connect","drive","create","revise","run","claim","attach","resolve",
                         "status","read","review","reset","analyze","assemble","render","finish","export"}))
    parser.add_argument("project",nargs="?",type=Path)
    parser.add_argument("--input",help="JSON object file, or - for stdin")
    parser.add_argument("--agent",choices=["codex","claude","gemini","dsh"],help="print MCP config for connect only")
    args=parser.parse_args()
    if args.action=="connect":
        if not args.agent or args.project or args.input:
            parser.error("connect --agent codex|claude|gemini|dsh")
        print(connection(args.agent))
        sys.exit(0)
    if args.agent:
        parser.error("--agent requires connect")
    try:
        params=(json.load(sys.stdin,object_pairs_hook=unique) if args.input=="-" else
                read(Path(args.input)) if args.input else {})
        if args.action=="drive":
            import director_worker
            result=director_worker.drive(execute,args.project,**params)
        else:
            result=public_execute(args.action,args.project,**params)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except Exception as exc:
        sys.exit(f"{type(exc).__name__} {exc}")
